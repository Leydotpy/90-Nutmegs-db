from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from asgiref.sync import async_to_sync
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from domains.content.commands import ShowDraft
from domains.content.services import Target
from domains.events.models import EventRecord, QuarantinedMessage
from domains.events.outbox import dispatch_one
from domains.media.intents import PLATFORM, ticket
from domains.media.lifecycle import cleanup, withdraw
from domains.media.models import Kind, Removal, Role
from domains.media.models import State as MediaState
from domains.media.ports import Evidence, Format
from domains.processing.commands import Conflict, Step, cancel, plan, reserve_output
from domains.processing.limits import Busy
from domains.processing.models import ProcessingAttempt, ProcessingJob, State, Workflow
from domains.processing.reconcile import reconcile, recover, sweep
from domains.processing.results import consume
from domains.processing.selectors import pressure, recent, report
from integrations.event_routes import EventRoute
from integrations.registry import capability_owner
from integrations.validation import MachinePeer
from integrations.wiring import production_adapter
from nutmegs.contracts.v1 import services_pb2 as w
from tests.service_fakes import MemoryTransport
from tests.test_events import together
from tests.test_media import ART, AUDIO, VIDEO, MediaFixture

NORMALISE = Step(w.AUDIO_NORMALISE)
WAVEFORM = Step(w.AUDIO_WAVEFORM, (0,), True)
AUDIO_ROUTE = EventRoute("django.jobs", "processor.audio", PLATFORM)
SOUND = Format("mp3", "mp3", 128, 44100, 1250)


class Worker:
    """Only this module simulates the processor's authenticated control channel."""

    def __init__(self):
        self.offers = [w.AUDIO_NORMALISE, w.AUDIO_WAVEFORM, w.IMAGE_RESIZE, w.VIDEO_ENCODE]
        self.outage = False
        self.state = w.RUNNING
        self.calls = []
        self.foreign = False

    async def inspect(self, service, request, *, timeout):
        if not 0 < timeout <= 2 or request.tenant_id != str(PLATFORM):
            raise AssertionError
        kind = request.WhichOneof("query")
        self.calls.append((kind, service))
        if self.outage:
            raise TimeoutError
        peer = MachinePeer(
            service, "django.jobs", frozenset({"reply." + kind}), frozenset({str(PLATFORM)})
        )
        reply = w.ControlReply(
            request_id=request.request_id, tenant_id=request.tenant_id, schema_version=1
        )
        if self.foreign:
            reply.tenant_id = str(uuid4())
        if kind == "capabilities":
            reply.capabilities.SetInParent()
            for op in self.offers:
                if capability_owner(op) == service:
                    reply.capabilities.supported.add(operation=op, profile_version=1)
        else:
            reply.job.attempt.CopyFrom(request.job.attempt)
            reply.job.state = self.state
        return reply, peer


def result(command, *, state=w.SUCCEEDED, failure=0, version=None, kind=w.AUDIO):
    event = w.Event(
        event_id=str(uuid4()), schema_version=1, type="processing.attempt.finished",
        tenant_id=command.tenant_id, producer=capability_owner(command.job_submitted.attempt.capability.operation),
        aggregate_type="attempt", aggregate_id=command.job_submitted.attempt.attempt_id,
        aggregate_version=1, correlation_id=command.correlation_id, causation_id=command.event_id,
    )
    event.occurred_at.FromDatetime(timezone.now())
    body = event.job_result
    body.attempt.CopyFrom(command.job_submitted.attempt)
    body.completed_at.CopyFrom(event.occurred_at)
    body.build_id = str(uuid4())
    body.state = state
    body.failure = failure
    body.retryable = failure in (w.UNAVAILABLE, w.OVER_CAPACITY)
    if version:
        body.outputs.add(
            object=ticket(version).ref.message(), kind=kind, sha256=version.intent.expected_sha256,
            size_bytes=version.intent.expected_bytes,
        )
    return event


def deliver(event, peer=None):
    route = EventRoute(event.producer, "django.jobs", PLATFORM)
    port = MemoryTransport(peer or route.peer)
    port.queue.append((event.SerializeToString(), port.peer))
    async_to_sync(consume)(event.producer, port)
    return port


def dispatch(route=AUDIO_ROUTE):
    queue = MemoryTransport(route.peer)
    if not async_to_sync(dispatch_one)(route, queue):
        raise AssertionError("Missing dispatch")
    return w.Event.FromString(queue.queue.popleft()[0])


class ProcessingFixture(MediaFixture):
    def setUp(self):
        super().setUp()
        self.source = self.finish(self.issued())
        self.port = Worker()

    def request(self, steps=(NORMALISE,), key=None, source=None, **kwargs):
        return plan(
            self.editor, self.target, (source or self.source).pk, steps, key=key or uuid4(), **kwargs
        )

    def start(self, steps=(NORMALISE,)):
        self.flow = self.request(steps)
        reconcile(self.flow.pk, self.port)
        return dispatch()

    def status(self):
        return report(self.editor, self.target, self.flow.pk)

    def reserve_destination(self, command, spec=AUDIO):
        return reserve_output(
            self.editor, self.target, self.flow.pk, UUID(command.job_submitted.attempt.attempt_id),
            content_type=spec.content_type, size=spec.size, sha256=spec.sha256, store=self.store,
        )

    def issue_destination(self, command, spec=AUDIO, media=SOUND):
        item = self.reserve_destination(command, spec)
        self.assertEqual(item.pk, self.reserve_destination(command, spec).pk)
        self.issue(item)
        item.refresh_from_db()
        info = ticket(item.version)
        self.store.answer = Evidence(
            info.ref, info.resource, "generation-output", uuid4(), timezone.now(), spec.sha256,
            spec.size, spec.content_type, True, True, media,
        )
        return item

    def success(self, command):
        return result(command, version=self.finish(self.issue_destination(command)))

    def due(self):
        self.flow.jobs.update(available_at=timezone.now())
        reconcile(self.flow.pk, self.port)


class IntentTests(ProcessingFixture, TransactionTestCase):
    def test_authorization_scope_idempotency_and_private_inputs(self):
        key = uuid4()
        flow = self.request(key=key)
        self.assertEqual(self.request(key=key).pk, flow.pk)
        with self.assertRaises(Conflict):
            self.request((NORMALISE, WAVEFORM), key)
        other = Target.of(self.make(ShowDraft("other", "Other", "en")))
        for call in (
            lambda: plan(self.editor, other, self.source.pk, (NORMALISE,), key=uuid4()),
            lambda: report(self.editor, other, flow.pk),
            lambda: recover(self.editor, other, flow.pk),
            lambda: cancel(self.editor, other, flow.pk),
        ):
            with self.assertRaises(PermissionDenied):
                call()
        child = self.finish(self.issued(replace(AUDIO, role=Role.RENDITION, source_id=self.source.pk)))
        with self.assertRaises(PermissionDenied):
            self.request(source=child)
        self.allowed = False
        with self.assertRaises(PermissionDenied):
            self.request(key=key)
        with self.assertRaises(PermissionDenied):
            cancel(self.editor, self.target, flow.pk)
        self.assertEqual(Workflow.objects.count(), 1)

    def test_reject_cycles_changed_operations_and_unknown_profiles(self):
        for steps in (
            (), (NORMALISE, NORMALISE), (Step(w.IMAGE_RESIZE),), (Step(w.AI_SUMMARISE),),
            (Step(w.AUDIO_NORMALISE, (1,)), WAVEFORM), (Step("command"),), (WAVEFORM,),
            (Step(w.AUDIO_NORMALISE, optional=True), Step(w.AUDIO_WAVEFORM, (0,))),
        ):
            with self.assertRaises(ValidationError):
                self.request(steps)
        with self.assertRaises(ValidationError):
            self.request(budget=timedelta(days=2))
        with self.assertRaises(ImproperlyConfigured):
            production_adapter("processing")
        flow = self.request((NORMALISE, WAVEFORM))
        first, second = flow.jobs.order_by("position")
        with self.assertRaises(IntegrityError), transaction.atomic():
            first.requires.add(second)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Workflow.objects.filter(pk=flow.pk).update(tenant_id=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            flow.jobs.update(profile=2)

    def test_concurrent_request_and_reconciliation_create_one_lease(self):
        key = uuid4()
        ids = together(2, lambda _: self.request(key=key).pk)
        self.assertEqual(len(set(ids)), 1)
        together(2, lambda _: reconcile(ids[0], self.port))
        self.assertEqual(ProcessingAttempt.objects.count(), 1)
        self.assertEqual(EventRecord.objects.count(), 1)

    def test_editor_pages_and_bounded_history(self):
        for _ in range(3):
            self.flow = self.request((NORMALISE, WAVEFORM))
        page = recent(self.editor, self.target, limit=2)
        tail = recent(self.editor, self.target, before=page[-1])
        self.assertEqual(len(set(page + tail)), 3)
        with self.assertRaises(ValueError):
            recent(self.editor, self.target, limit=100)
        with CaptureQueriesContext(connection) as captured:
            self.assertEqual(len(self.status().steps), 2)
        self.assertLessEqual(len(captured), 7)
        self.assertEqual(pressure()["queued"], 6)

    def test_admission_and_dispatch_backpressure_preserve_idempotency(self):
        key = uuid4()
        with patch("domains.processing.limits.MAX_WORKFLOWS", 1):
            self.flow = self.request(key=key)
            self.request(key=key)
            with self.assertRaises(Busy):
                self.request()
        with patch("domains.processing.limits.MAX_PENDING", 1), self.assertRaises(Busy):
            self.request()
        with patch("domains.processing.limits.MAX_RATE", 0):
            self.assertEqual(sweep(self.port, 1), 1)
        self.assertEqual(pressure()["saturated"], 1)
        with patch("domains.processing.limits.MAX_ACTIVE", 0):
            self.due()
        self.assertFalse(ProcessingAttempt.objects.exists())
        recover(self.editor, self.target, self.flow.pk)
        self.due()
        self.assertEqual(pressure()["active"], 1)
        with self.assertRaises(ValueError):
            sweep(self.port, 0)

    def test_two_other_operation_families_use_their_own_routes(self):
        for spec, op, kind, media in (
            (VIDEO, w.VIDEO_ENCODE, w.VIDEO, Format("mp4", "h264", duration_ms=5000, width=640, height=480)),
            (replace(ART, role=Role.MASTER), w.IMAGE_RESIZE, w.IMAGE, Format("png", width=200, height=200)),
        ):
            self.store.resource = "source-" + str(op)
            source = self.finish(self.issued(spec))
            self.flow = self.request((Step(op),), source=source)
            reconcile(self.flow.pk, self.port)
            request = dispatch(EventRoute("django.jobs", capability_owner(op), PLATFORM))
            self.assertEqual(request.job_submitted.inputs[0], ticket(source).ref.message())
            self.store.resource = "out-" + str(op)
            item = self.issue_destination(request, spec, media)
            output = self.finish(item)
            self.assertEqual(output.asset.kind, Kind.VIDEO if op == w.VIDEO_ENCODE else Kind.IMAGE)
            deliver(result(request, version=output, kind=kind))
            self.assertEqual(self.status().state, "SUCCEEDED")


class ResultTests(ProcessingFixture, TransactionTestCase):
    def test_success_redelivery_semantic_duplicate_and_immutable_terminal(self):
        command = self.start()
        event = self.success(command)
        deliver(event)
        deliver(event)
        self.assertEqual(self.status().state, "SUCCEEDED")
        lease = ProcessingAttempt.objects.get()
        self.assertEqual(lease.build_id, UUID(event.job_result.build_id))
        self.assertEqual(self.status().steps[0].history[0].output, lease.destination_id)
        self.assertEqual(EventRecord.objects.filter(state="done").count(), 2)
        event.event_id = str(uuid4())
        self.assertTrue(deliver(event).quarantined)
        self.assertEqual(QuarantinedMessage.objects.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProcessingAttempt.objects.update(state=State.FAILED)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProcessingJob.objects.update(state=State.RUNNING)

    def test_missing_scope_wrong_service_wrong_tenant_and_unsupported_profile(self):
        command = self.start()
        event = self.success(command)
        peer = EventRoute("processor.audio", "django.jobs", PLATFORM).peer
        for wrong in (
            replace(peer, tenants=frozenset()), replace(peer, scopes=frozenset()),
            replace(peer, audience="other"), replace(peer, service="processor.video"),
        ):
            self.assertTrue(deliver(event, wrong).quarantined)
        event.tenant_id = str(uuid4())
        self.assertTrue(deliver(event).quarantined)
        event.tenant_id = str(PLATFORM)
        event.job_result.attempt.capability.profile_version = 2
        self.assertTrue(deliver(event).quarantined)
        self.assertEqual(self.status().completed, 0)
        self.assertEqual(EventRecord.objects.count(), 1)

    def test_partial_derivative_failure_keeps_original_and_success(self):
        first = self.start((NORMALISE, WAVEFORM))
        self.assertEqual(ProcessingAttempt.objects.count(), 1)
        deliver(self.success(first))
        reconcile(self.flow.pk, self.port)
        second = dispatch()
        self.assertEqual(second.job_submitted.attempt.capability.operation, w.AUDIO_WAVEFORM)
        deliver(result(second, state=w.FAILED, failure=w.BAD_INPUT))
        report = self.status()
        self.assertEqual((report.state, report.completed), ("PARTIAL", 2))
        self.assertIsNotNone(report.steps[0].history[0].output)
        self.source.refresh_from_db()
        self.assertEqual(self.source.state, MediaState.READY)
        self.assertFalse(Removal.objects.exists())

    def test_withdrawal_during_completion_fences_and_retires_only_reserved_output(self):
        request = self.start()
        event = self.success(request)
        withdraw(self.editor, self.target, self.source.pk)
        deliver(event)
        self.flow.refresh_from_db()
        self.assertIsNotNone(self.flow.withdrawn_at)
        self.assertEqual(self.status().state, "WITHDRAWN")
        attempt = ProcessingAttempt.objects.get()
        self.assertEqual(attempt.state, State.CANCELLED)
        self.assertEqual(attempt.destination.state, MediaState.WITHDRAWN)
        self.assertTrue(QuarantinedMessage.objects.filter(reason="WITHDRAWN").exists())
        self.assertFalse(cleanup(self.store, attempt.destination.removal.pk))
        self.assertEqual(dispatch().type, "processing.job.cancel_requested")

    def test_checksum_rejected_and_receipt_not_committed_as_success(self):
        command = self.start()
        event = self.success(command)
        event.job_result.outputs[0].sha256 = "f" * 64
        self.assertTrue(deliver(event).quarantined)
        self.assertEqual(EventRecord.objects.get(event_id=event.event_id).reason, "CONFLICT")
        self.assertEqual(self.status().completed, 0)


class SchemaTests(ProcessingFixture, TransactionTestCase):
    def test_round_trip_and_populated_rollback_guard(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("processing", None)])
        self.assertNotIn(Workflow._meta.db_table, connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        self.request()
        with self.assertRaisesRegex(DatabaseError, "Preserve populated processing"):
            MigrationExecutor(connection).migrate([("processing", None)])
        self.assertEqual(Workflow.objects.count(), 1)
