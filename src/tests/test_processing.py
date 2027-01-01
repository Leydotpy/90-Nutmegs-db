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
from domains.events.outbox import claim, dispatch_one, settle
from domains.events.records import LEASE
from domains.media.intents import PLATFORM, ticket
from domains.media.lifecycle import cleanup, withdraw
from domains.media.models import Kind, Removal, Role
from domains.media.models import State as MediaState
from domains.media.ports import Conflict as UploadConflict
from domains.media.ports import Evidence, Format
from domains.processing.commands import Conflict, Step, cancel, plan, reserve_output
from domains.processing.limits import Busy
from domains.processing.models import ProcessingAttempt, ProcessingJob, State, Workflow
from domains.processing.reconcile import reconcile, recover, sweep
from domains.processing.results import consume
from domains.processing.selectors import pressure, recent, report
from integrations.event_routes import EventRoute
from integrations.registry import MAX_ATTEMPTS, capability_owner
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
        event_id=str(uuid4()),
        schema_version=1,
        type="processing.attempt.finished",
        tenant_id=command.tenant_id,
        producer=capability_owner(command.job_submitted.attempt.capability.operation),
        aggregate_type="attempt",
        aggregate_id=command.job_submitted.attempt.attempt_id,
        aggregate_version=1,
        correlation_id=command.correlation_id,
        causation_id=command.event_id,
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
            object=ticket(version).ref.message(),
            kind=kind,
            sha256=version.intent.expected_sha256,
            size_bytes=version.intent.expected_bytes,
        )
    return event


def deliver(event, peer=None):
    route = EventRoute(event.producer, "django.jobs", PLATFORM)
    port = MemoryTransport(route.peer)
    port.queue.append((event.SerializeToString(), peer or port.peer))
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
            self.editor,
            self.target,
            (source or self.source).pk,
            steps,
            key=key or uuid4(),
            **kwargs,
        )

    def start(self, steps=(NORMALISE,)):
        self.flow = self.request(steps)
        reconcile(self.flow.pk, self.port)
        return dispatch()

    def status(self):
        return report(self.editor, self.target, self.flow.pk)

    def reserve_destination(self, command, spec=AUDIO):
        return reserve_output(
            self.editor,
            self.target,
            self.flow.pk,
            UUID(command.job_submitted.attempt.attempt_id),
            content_type=spec.content_type,
            size=spec.size,
            sha256=spec.sha256,
            store=self.store,
        )

    def issue_destination(self, command, spec=AUDIO, media=SOUND):
        item = self.reserve_destination(command, spec)
        self.assertEqual(item.pk, self.reserve_destination(command, spec).pk)
        self.issue(item)
        item.refresh_from_db()
        info = ticket(item.version)
        self.store.answer = Evidence(
            info.ref,
            info.resource,
            "generation-output",
            uuid4(),
            timezone.now(),
            spec.sha256,
            spec.size,
            spec.content_type,
            True,
            True,
            media,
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
        child = self.finish(
            self.issued(replace(AUDIO, role=Role.RENDITION, source_id=self.source.pk))
        )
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
            (),
            (NORMALISE, NORMALISE),
            (Step(w.IMAGE_RESIZE),),
            (Step(w.AI_SUMMARISE),),
            (Step(w.AUDIO_NORMALISE, (1,)), WAVEFORM),
            (Step("command"),),
            (WAVEFORM,),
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
            (
                VIDEO,
                w.VIDEO_ENCODE,
                w.VIDEO,
                Format("mp4", "h264", duration_ms=5000, width=640, height=480),
            ),
            (
                replace(ART, role=Role.MASTER),
                w.IMAGE_RESIZE,
                w.IMAGE,
                Format("png", width=200, height=200),
            ),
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
            replace(peer, tenants=frozenset()),
            replace(peer, scopes=frozenset()),
            replace(peer, audience="other"),
            replace(peer, service="processor.video"),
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


class RecoveryTests(ProcessingFixture, TransactionTestCase):
    def test_outage_wrong_responder_and_profile_negotiation_fail_closed(self):
        self.flow = self.request()
        self.port.outage = True
        reconcile(self.flow.pk, self.port)
        self.assertEqual(self.status().steps[0].reason, "DEADLINE_EXCEEDED")
        self.port.outage = False
        self.port.foreign = True
        self.due()
        self.assertEqual(self.status().steps[0].reason, "DENIED")
        self.port.foreign = False
        self.port.offers = []
        self.due()
        self.assertEqual(self.status().steps[0].reason, "UNSUPPORTED")
        self.assertFalse(EventRecord.objects.exists())
        self.port.offers = [w.AUDIO_NORMALISE]
        self.due()
        self.assertEqual(dispatch().aggregate_version, 1)

    def test_outbox_and_lease_roll_back_together(self):
        self.flow = self.request()
        with patch("domains.processing.messages.enqueue", side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                reconcile(self.flow.pk, self.port)
        self.assertFalse(ProcessingAttempt.objects.exists())
        self.assertFalse(EventRecord.objects.exists())
        self.assertEqual(self.flow.jobs.get().state, State.QUEUED)
        reconcile(self.flow.pk, self.port)
        self.assertEqual(dispatch().aggregate_version, 1)

    def test_publish_crash_reclaims_same_bytes_and_accepts_once(self):
        self.flow = self.request()
        reconcile(self.flow.pk, self.port)
        first = claim(AUDIO_ROUTE)
        event = self.success(w.Event.FromString(first.frame))
        # A publish succeeded but the broker acknowledgement was lost.
        self.assertTrue(deliver(event).queue)
        self.assertEqual(self.status().completed, 0)
        later = timezone.now() + LEASE
        again = claim(AUDIO_ROUTE, now=later)
        self.assertEqual(first.frame, again.frame)
        self.assertFalse(settle(first, now=later))
        self.assertTrue(settle(again, now=later))
        EventRecord.objects.filter(event_id=event.event_id).update(available_at=timezone.now())
        deliver(event)
        self.assertEqual(self.status().state, "SUCCEEDED")
        self.assertEqual(ProcessingAttempt.objects.count(), 1)

    def test_handler_crash_rolls_back_progress_and_replays_durably(self):
        event = self.success(self.start())
        with patch.object(ProcessingJob, "save", side_effect=RuntimeError("crash")):
            self.assertTrue(deliver(event).queue)
        self.assertIsNone(ProcessingAttempt.objects.get().result_id)
        self.assertEqual(self.status().completed, 0)
        EventRecord.objects.filter(event_id=event.event_id).update(available_at=timezone.now())
        deliver(event)
        self.assertEqual(self.status().state, "SUCCEEDED")

    def test_lost_ack_and_concurrent_results_create_one_effect(self):
        event = self.success(self.start())
        together(2, lambda _: deliver(event))
        self.assertEqual(self.status().state, "SUCCEEDED")
        self.assertEqual(
            EventRecord.objects.filter(event_id=event.event_id, state="done").count(), 1
        )

    def test_only_verified_result_can_finish_and_snapshots_never_regress(self):
        request = self.start()
        for control, expected in (
            (w.ACCEPTED, State.ACCEPTED),
            (w.RUNNING, State.RUNNING),
            (w.ACCEPTED, State.RUNNING),
            (w.SUCCEEDED, State.RUNNING),
        ):
            self.port.state = control
            reconcile(self.flow.pk, self.port)
            self.assertEqual(self.status().steps[0].state, expected)
        self.assertEqual(self.status().steps[0].reason, "AWAITING_RESULT")
        item = self.issue_destination(request)
        event = result(request, version=item.version)
        self.assertTrue(deliver(event).queue)
        self.assertEqual(self.status().completed, 0)
        self.finish(item)
        EventRecord.objects.filter(event_id=event.event_id).update(available_at=timezone.now())
        deliver(event)
        self.assertEqual(self.status().state, "SUCCEEDED")

    def test_timeout_uses_fresh_lease_and_quarantines_late_attempt(self):
        first = self.start()
        stale = self.success(first)
        lease = ProcessingAttempt.objects.get()
        with patch("domains.processing.reconcile.timezone.now", return_value=lease.expires_at):
            reconcile(self.flow.pk, self.port)
        lease.refresh_from_db()
        self.assertEqual(lease.state, State.EXPIRED)
        self.assertEqual(lease.destination.state, MediaState.WITHDRAWN)
        self.due()
        second = dispatch()
        self.assertEqual(first.job_submitted.idempotency_key, second.job_submitted.idempotency_key)
        self.assertEqual(second.aggregate_version, 2)
        self.assertEqual(second.job_submitted.attempt.number, 2)
        self.assertNotEqual(
            first.job_submitted.attempt.attempt_id, second.job_submitted.attempt.attempt_id
        )
        self.assertTrue(deliver(stale).quarantined)
        self.assertEqual(self.status().completed, 0)
        deliver(self.success(second))
        self.assertEqual(self.status().state, "SUCCEEDED")

    def test_unpublished_submit_expiry_never_retries_behind_stream_gap(self):
        self.flow = self.request()
        reconcile(self.flow.pk, self.port)
        lease = ProcessingAttempt.objects.get()
        with patch("domains.processing.reconcile.timezone.now", return_value=lease.expires_at):
            reconcile(self.flow.pk, self.port)
        self.assertEqual(self.status().steps[0].reason, "OUTBOX_UNRESOLVED")
        self.assertEqual(ProcessingAttempt.objects.count(), 1)

    def test_absolute_deadline_prevents_dispatch_and_late_success(self):
        self.flow = self.request()
        with patch("domains.processing.reconcile.timezone.now", return_value=self.flow.deadline):
            reconcile(self.flow.pk, self.port)
        self.assertEqual(self.status().steps[0].state, State.EXPIRED)
        self.assertFalse(EventRecord.objects.exists())
        command = self.start()
        event = self.success(command)
        with patch("domains.processing.reconcile.timezone.now", return_value=self.flow.deadline):
            deliver(event)
            reconcile(self.flow.pk, self.port)
        self.assertEqual(self.status().steps[0].state, State.EXPIRED)
        self.assertEqual(ProcessingAttempt.objects.count(), 1)

    def test_bounded_retry_jitter_and_dependency_failure(self):
        request = self.start((NORMALISE, WAVEFORM))
        for number in range(1, MAX_ATTEMPTS + 1):
            self.assertEqual(request.job_submitted.attempt.number, number)
            deliver(result(request, state=w.FAILED, failure=w.OVER_CAPACITY))
            job = self.flow.jobs.get(position=0)
            if number < MAX_ATTEMPTS:
                self.assertEqual(job.state, State.QUEUED)
                self.assertGreater(job.available_at, timezone.now())
                reconcile(self.flow.pk, self.port)
                self.assertEqual(ProcessingAttempt.objects.count(), number)
                self.due()
                request = dispatch()
        reconcile(self.flow.pk, self.port)
        self.assertEqual(ProcessingAttempt.objects.count(), MAX_ATTEMPTS)
        self.assertEqual(self.status().state, "FAILED")
        self.assertEqual(self.status().steps[1].reason, "DEPENDENCY_FAILED")

    def test_cancel_is_idempotent_and_stale_success_cannot_revive_work(self):
        request = self.start()
        success = self.success(request)
        cancel(self.editor, self.target, self.flow.pk)
        cancel(self.editor, self.target, self.flow.pk)
        message = dispatch()
        self.assertEqual(message.aggregate_version, 2)
        self.assertEqual(message.job_cancel_requested.attempt, request.job_submitted.attempt)
        self.assertEqual(message.causation_id, request.event_id)
        self.assertEqual(self.status().state, "CANCELLING")
        with self.assertRaises(Conflict):
            self.reserve_destination(request)
        deliver(result(request, state=w.CANCELLED))
        self.assertTrue(deliver(success).quarantined)
        self.assertEqual(self.status().state, "CANCELLED")
        self.assertTrue(Removal.objects.exists())
        self.assertEqual(EventRecord.objects.filter(mailbox="outbox").count(), 2)

    def test_prepared_completion_can_win_until_cancellation_is_accepted(self):
        event = self.success(self.start())
        cancel(self.editor, self.target, self.flow.pk)
        deliver(event)
        self.assertEqual(self.status().state, "SUCCEEDED")
        self.assertFalse(Removal.objects.exists())

    def test_queued_cancel_and_unacknowledged_cancellation_expiry(self):
        self.flow = self.request()
        cancel(self.editor, self.target, self.flow.pk)
        self.assertEqual(self.status().state, "CANCELLED")
        self.assertFalse(EventRecord.objects.exists())
        self.start()
        cancel(self.editor, self.target, self.flow.pk)
        until = ProcessingAttempt.objects.get().expires_at
        with patch("domains.processing.reconcile.timezone.now", return_value=until):
            reconcile(self.flow.pk, self.port)
        self.assertEqual(self.status().steps[0].reason, "CANCEL_TIMEOUT")
        self.assertEqual(self.status().state, "CANCELLED")

    def test_sweep_retires_even_previously_accepted_derivatives(self):
        deliver(self.success(self.start()))
        reconcile(self.flow.pk, self.port)
        withdraw(self.editor, self.target, self.source.pk)
        self.assertIsNone(self.status().steps[0].history[0].output)
        self.assertEqual(sweep(self.port), 1)
        self.assertEqual(self.status().state, "WITHDRAWN")
        self.assertEqual(ProcessingAttempt.objects.get().destination.state, MediaState.WITHDRAWN)
        self.assertEqual(sweep(self.port), 0)


class VerificationTests(ProcessingFixture, TransactionTestCase):
    def test_invalid_manifests_are_never_attached(self):
        for field, value in (
            ("size_bytes", 101),
            ("duration_ms", 99),
            ("kind", w.IMAGE),
            ("revision", 2),
            ("object_id", str(uuid4())),
            ("asset_id", str(uuid4())),
        ):
            event = self.success(self.start())
            artifact = event.job_result.outputs[0]
            target = artifact.object if field in ("revision", "object_id", "asset_id") else artifact
            setattr(target, field, value)
            self.assertTrue(deliver(event).quarantined)
            self.assertEqual(self.status().completed, 0)
        self.assertFalse(ProcessingAttempt.objects.filter(state=State.SUCCEEDED).exists())

    def test_sibling_revision_with_valid_digest_and_parent_is_still_foreign(self):
        request = self.start()
        expected = self.finish(self.issue_destination(request))
        sibling = self.finish(
            self.issued(replace(AUDIO, role=Role.RENDITION, source_id=self.source.pk))
        )
        self.assertTrue(deliver(result(request, version=sibling)).quarantined)
        self.assertEqual(self.status().completed, 0)
        cancel(self.editor, self.target, self.flow.pk)
        end = ProcessingAttempt.objects.get().expires_at
        with patch("domains.processing.reconcile.timezone.now", return_value=end):
            reconcile(self.flow.pk, self.port)
        self.assertTrue(Removal.objects.filter(version=expected).exists())
        self.assertFalse(Removal.objects.filter(version=sibling).exists())

    def test_wrong_causal_command_and_input_reuse_are_rejected(self):
        first = self.start()
        event = self.success(first)
        event.causation_id = str(uuid4())
        self.assertTrue(deliver(event).quarantined)
        second = self.start()
        self.assertTrue(deliver(result(second, version=self.source)).quarantined)
        self.assertFalse(ProcessingAttempt.objects.exclude(result_id=None).exists())

    def test_independent_verifier_failure_cannot_be_overridden_by_worker(self):
        command = self.start()
        item = self.issue_destination(command)
        self.store.answer = replace(self.store.answer, sha256="c" * 64)
        version = self.finish(item)
        self.assertEqual(version.state, MediaState.QUARANTINED)
        self.assertTrue(deliver(result(command, version=version)).quarantined)
        self.assertEqual(self.status().completed, 0)
        self.assertFalse(Removal.objects.filter(version=self.source).exists())

    def test_cancellation_during_output_allocation_leaves_no_orphan(self):
        request = self.start()
        item = self.reserve_destination(request)
        issue = self.store.issue

        def during_issue(ticket, *, timeout):
            cancel(self.editor, self.target, self.flow.pk)
            deliver(result(request, state=w.CANCELLED))
            return issue(ticket, timeout=timeout)

        with patch.object(self.store, "issue", side_effect=during_issue):
            self.issue(item)
        self.assertEqual(self.status().state, "CANCELLED")
        sweep(self.port)
        sweep(self.port)
        self.assertEqual(Removal.objects.filter(version=item.version).count(), 1)
        self.assertFalse(Removal.objects.filter(version=self.source).exists())

    def test_another_editor_cannot_bind_a_destination_or_change_its_manifest(self):
        request = self.start()
        actor = self.grant
        self.grant = replace(actor, actor_id=uuid4())
        with self.assertRaises(PermissionDenied):
            self.reserve_destination(request)
        self.grant = actor
        destination = self.reserve_destination(request)
        with self.assertRaisesRegex(UploadConflict, "retry_conflict"):
            self.reserve_destination(request, replace(AUDIO, size=800))
        self.assertEqual(ProcessingAttempt.objects.get().destination_id, destination.version_id)

    def test_withdrawn_output_is_rejected_even_when_the_attempt_is_current(self):
        command = self.start()
        event = self.success(command)
        output = ProcessingAttempt.objects.get().destination
        withdraw(self.editor, self.target, output.pk)
        self.assertTrue(deliver(event).quarantined)
        self.assertIsNone(ProcessingAttempt.objects.get().result_id)
        self.assertEqual(self.status().completed, 0)
