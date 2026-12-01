import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from io import StringIO
from threading import Barrier
from uuid import UUID, uuid4

import psycopg
from asgiref.sync import async_to_sync
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase
from django.utils import timezone
from psycopg import sql

from domains.events.inbox import apply_record, consume_one, stage
from domains.events.models import EventRecord, OperatorAudit, QuarantinedMessage, StreamPosition
from domains.events.outbox import claim, dispatch_one, enqueue, settle
from domains.events.records import LEASE, MAX_ATTEMPTS, REPLAY_HORIZON, prune
from integrations.event_routes import EventRoute
from integrations.validation import ContractError
from nutmegs.contracts.v1 import services_pb2 as w
from tests.service_fakes import MemoryTransport
from tests.test_contracts import sample

IDENTITY = EventRoute("django.identity", "identity.lifecycle", None)
SUBSCRIPTION = "lifecycle"


def identity(sequence=1, subject=None):
    event = sample("identity")
    event.event_id = str(uuid4())
    event.aggregate_id = str(subject or uuid4())
    event.aggregate_version = sequence
    event.occurred_at.FromDatetime(timezone.now())
    return event


def together(workers, work):
    barrier = Barrier(workers)

    def call(i):
        try:
            barrier.wait(5)
            return work(i)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as executor:
        return list(executor.map(call, range(workers)))


class EventTests(TransactionTestCase):
    def test_rollback_visibility_and_commit(self):
        event = identity()
        with self.assertRaises(transaction.TransactionManagementError):
            enqueue(event, IDENTITY)
        with self.assertRaisesMessage(RuntimeError, "rollback"):
            with transaction.atomic():
                Group.objects.create(name="domain-write")
                enqueue(event, IDENTITY)
                # A second DB connection sees only committed records.
                self.assertIsNone(together(1, lambda _: claim(IDENTITY))[0])
                with self.assertRaises(transaction.TransactionManagementError):
                    claim(IDENTITY)
                raise RuntimeError("rollback")
        self.assertFalse(EventRecord.objects.exists())
        self.assertFalse(StreamPosition.objects.exists())
        self.assertFalse(Group.objects.exists())
        with transaction.atomic():
            Group.objects.create(name="domain-write")
            first = enqueue(event, IDENTITY)
        with transaction.atomic():
            self.assertEqual(enqueue(event, IDENTITY), first)
        self.assertEqual(claim(IDENTITY).record_id, first)

    def test_concurrent_writers_and_dispatchers_use_postgres_locks(self):
        event = identity()

        def append(_):
            with transaction.atomic():
                return enqueue(event, IDENTITY)

        self.assertEqual(len(set(together(4, append))), 1)
        with transaction.atomic():
            enqueue(identity(2, event.aggregate_id), IDENTITY)
            for _ in range(3):
                enqueue(identity(), IDENTITY)
        claimed = together(6, lambda _: claim(IDENTITY))
        actual = [item for item in claimed if item]
        self.assertEqual(len(actual), 4)
        self.assertEqual(len({c.record_id for c in actual}), 4)
        self.assertFalse(EventRecord.objects.filter(sequence=2, state="leased").exists())
        for lease in actual:
            self.assertTrue(settle(lease))
        self.assertEqual(EventRecord.objects.get(pk=claim(IDENTITY).record_id).sequence, 2)

    def test_an_open_row_lock_does_not_delay_an_independent_stream(self):
        with transaction.atomic():
            held = enqueue(identity(), IDENTITY)
            free = enqueue(identity(), IDENTITY)
        with transaction.atomic():
            EventRecord.objects.select_for_update().get(pk=held)
            self.assertEqual(together(1, lambda _: claim(IDENTITY))[0].record_id, free)
        self.assertEqual(claim(IDENTITY).record_id, held)

    def test_expired_lease_cannot_ack_or_change_a_new_attempt(self):
        with transaction.atomic():
            enqueue(identity(), IDENTITY)
        now = timezone.now()
        old = claim(IDENTITY, now=now)
        self.assertFalse(settle(old, now=now + LEASE))
        fresh = claim(IDENTITY, now=now + LEASE)
        self.assertEqual(old.frame, fresh.frame)
        self.assertNotEqual(old.token, fresh.token)
        self.assertFalse(settle(old, w.UNAVAILABLE, now=now + LEASE))
        self.assertTrue(settle(fresh, now=now + LEASE))

    def test_retry_backoff_exhaustion_and_blocked_successor(self):
        event = identity()
        with transaction.atomic():
            record = enqueue(event, IDENTITY)
            enqueue(identity(2, event.aggregate_id), IDENTITY)
        now = timezone.now()
        for n in range(1, MAX_ATTEMPTS + 1):
            lease = claim(IDENTITY, now=now)
            self.assertTrue(settle(lease, w.UNAVAILABLE, now=now))
            row = EventRecord.objects.get(pk=record)
            if n < MAX_ATTEMPTS:
                self.assertGreater(row.available_at, now)
                self.assertLessEqual(row.available_at, now + timedelta(seconds=2**n))
                self.assertIsNone(claim(IDENTITY, now=now))
                now = row.available_at
        self.assertEqual((row.state, row.reason), ("dead", "UNAVAILABLE"))
        self.assertIsNone(claim(IDENTITY, now=now + timedelta(days=1)))

    def test_aggregate_collisions_and_expired_job(self):
        event = identity()
        with transaction.atomic():
            enqueue(event, IDENTITY)
        for conflicting in (identity(1, event.aggregate_id), identity(3, event.aggregate_id)):
            with self.assertRaisesRegex(ContractError, "CONFLICT"), transaction.atomic():
                enqueue(conflicting, IDENTITY)
        job = sample("submit")
        job.occurred_at.FromDatetime(timezone.now() - timedelta(minutes=5))
        job.job_submitted.deadline.FromDatetime(timezone.now() - timedelta(minutes=1))
        route = EventRoute("django.jobs", "processor.audio", UUID(job.tenant_id))
        with transaction.atomic():
            record = enqueue(job, route)
        port = MemoryTransport(route.peer)
        self.assertTrue(async_to_sync(dispatch_one)(route, port))
        self.assertEqual(EventRecord.objects.get(pk=record).reason, "EXPIRED")
        self.assertFalse(port.queue)

    def test_inbox_orders_events_and_only_commits_effects_once(self):
        first = identity()
        second = identity(2, first.aggregate_id)

        def effect(event):
            Group.objects.create(name=event.event_id)

        def accept(event):
            return stage(SUBSCRIPTION, IDENTITY, event.SerializeToString(), IDENTITY.peer)

        second_id = accept(second)
        self.assertEqual(apply_record(second_id, SUBSCRIPTION, IDENTITY, effect), "pending")
        self.assertFalse(Group.objects.exists())
        first_id = accept(first)
        actual = together(4, lambda _: apply_record(first_id, SUBSCRIPTION, IDENTITY, effect))
        self.assertIn("done", actual)
        self.assertTrue(set(actual) <= {"done", "leased"})
        self.assertEqual(accept(first), first_id)
        EventRecord.objects.filter(pk=second_id).update(available_at=timezone.now())
        self.assertEqual(apply_record(second_id, SUBSCRIPTION, IDENTITY, effect), "done")
        self.assertEqual(Group.objects.count(), 2)
        self.assertEqual(StreamPosition.objects.get(mailbox="inbox." + SUBSCRIPTION).sequence, 2)
        # Another independent subscriber may consume the same event.
        other = stage("second", IDENTITY, first.SerializeToString(), IDENTITY.peer)
        self.assertNotEqual(other, first_id)

    def test_lost_inbox_lease_and_permanent_handler_constraint(self):
        event = identity()
        record = stage(SUBSCRIPTION, IDENTITY, event.SerializeToString(), IDENTITY.peer)
        row = EventRecord.objects.filter(pk=record)
        row.update(
            state="leased",
            lease_token=uuid4(),
            lease_until=timezone.now() - timedelta(seconds=1),
            attempts=MAX_ATTEMPTS,
        )
        self.assertEqual(
            apply_record(
                record, SUBSCRIPTION, IDENTITY, lambda _: self.fail("Expired attempt ran")
            ),
            "dead",
        )
        self.assertEqual(row.get().reason, "RETRY_EXHAUSTED")
        event = identity()
        record = stage(SUBSCRIPTION, IDENTITY, event.SerializeToString(), IDENTITY.peer)
        Group.objects.create(name="held")

        def collision(_):
            Group.objects.create(name="partial")
            Group.objects.create(name="held")

        self.assertEqual(apply_record(record, SUBSCRIPTION, IDENTITY, collision), "dead")
        self.assertFalse(Group.objects.filter(name="partial").exists())
        self.assertEqual(EventRecord.objects.get(pk=record).reason, "CONFLICT")

    def test_handler_rollback_quarantine_and_duplicate_receipt(self):
        event = identity()
        port = MemoryTransport(IDENTITY.peer)
        frame = event.SerializeToString()
        async_to_sync(port.publish)(frame, audience=IDENTITY.audience, timeout=1)

        def broken(_):
            Group.objects.create(name="partial")
            raise ValueError("private-fixture-detail")

        for _ in range(MAX_ATTEMPTS):
            EventRecord.objects.update(available_at=timezone.now())
            async_to_sync(consume_one)("lifecycle", IDENTITY, port, broken)
        row = EventRecord.objects.get()
        self.assertEqual((row.state, row.reason), ("dead", "HANDLER_FAILURE"))
        self.assertEqual(port.quarantined, [w.CONFLICT])
        self.assertFalse(Group.objects.exists())
        self.assertFalse(OperatorAudit.objects.filter(reason__contains="private").exists())

    def test_poison_ownership_hash_conflict_and_no_private_bytes(self):
        bad = b"private-fixture-value"
        port = MemoryTransport(IDENTITY.peer)
        async_to_sync(port.publish)(bad, audience=IDENTITY.audience, timeout=1)
        async_to_sync(consume_one)(
            "lifecycle", IDENTITY, port, lambda _: self.fail("Invalid frame delivered")
        )
        self.assertEqual(QuarantinedMessage.objects.get().digest, sha256(bad).hexdigest())
        self.assertFalse(EventRecord.objects.exists())
        event = identity()
        frame = event.SerializeToString()
        # Unknown additive field 100 is opaque to this consumer. Its digest still identifies the delivery.
        with_extra = frame + b"\xa2\x06" + bytes([len(bad)]) + bad
        with self.assertRaisesRegex(ContractError, "UNSUPPORTED"), transaction.atomic():
            enqueue(w.Event.FromString(with_extra), IDENTITY)
        record = stage(SUBSCRIPTION, IDENTITY, with_extra, IDENTITY.peer)
        self.assertNotIn(bad, EventRecord.objects.get(pk=record).frame_bytes())
        self.assertIsNone(stage(SUBSCRIPTION, IDENTITY, frame, IDENTITY.peer))
        self.assertIsNone(
            stage(
                SUBSCRIPTION,
                IDENTITY,
                identity(1, event.aggregate_id).SerializeToString(),
                IDENTITY.peer,
            )
        )
        foreign = EventRoute("media.plane", "django.live", uuid4())
        self.assertIsNone(stage(SUBSCRIPTION, IDENTITY, frame, foreign.peer))
        self.assertEqual(EventRecord.objects.count(), 1)

    def test_retention_keeps_high_water_marks_and_unresolved_gaps(self):
        event = identity()
        with transaction.atomic():
            enqueue(event, IDENTITY)
        self.assertTrue(settle(claim(IDENTITY)))
        record = stage(SUBSCRIPTION, IDENTITY, event.SerializeToString(), IDENTITY.peer)
        apply_record(record, SUBSCRIPTION, IDENTITY, lambda _: None)
        old = timezone.now() - REPLAY_HORIZON - timedelta(seconds=1)
        EventRecord.objects.update(settled_at=old)
        self.assertEqual(prune()["done"], 2)
        with self.assertRaisesRegex(ContractError, "CONFLICT"), transaction.atomic():
            enqueue(event, IDENTITY)
        self.assertIsNone(stage(SUBSCRIPTION, IDENTITY, event.SerializeToString(), IDENTITY.peer))
        with transaction.atomic():
            key = enqueue(identity(2, event.aggregate_id), IDENTITY)
        EventRecord.objects.filter(pk=key).update(
            state="dead", reason="RETRY_EXHAUSTED", created_at=old, settled_at=old
        )
        self.assertEqual(prune()["redacted"], 0)
        self.assertIsNotNone(EventRecord.objects.get(pk=key).frame)
        inbox = stage(
            SUBSCRIPTION,
            IDENTITY,
            identity(2, event.aggregate_id).SerializeToString(),
            IDENTITY.peer,
        )
        EventRecord.objects.filter(pk=inbox).update(
            state="dead", reason="HANDLER_FAILURE", settled_at=old
        )
        self.assertEqual(prune()["redacted"], 1)
        self.assertIsNone(EventRecord.objects.get(pk=inbox).frame)
        QuarantinedMessage.objects.update(created_at=old - timedelta(days=31))
        self.assertEqual(prune()["quarantine"], 1)

    def test_operator_permissions_metadata_and_audited_scoped_replay(self):
        tenant = uuid4()
        route = EventRoute("django.jobs", "processor.audio", tenant)
        event = sample("submit")
        event.tenant_id = str(tenant)
        event.occurred_at.FromDatetime(timezone.now())
        event.job_submitted.deadline.FromDatetime(timezone.now() + timedelta(hours=1))
        with transaction.atomic():
            record = enqueue(event, route)
        EventRecord.objects.filter(pk=record).update(
            state="dead", reason="UNAVAILABLE", settled_at=timezone.now()
        )
        actor = "event_operator_" + uuid4().hex[:10]
        grants = ["nm_event_" + op + "_" + tenant.hex for op in ("inspect", "replay")]
        credential = secrets.token_urlsafe(32)
        with connection.cursor() as cur:
            for role in [actor, *grants]:
                cur.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
            try:
                cur.execute(
                    sql.SQL(
                        "GRANT EXECUTE ON FUNCTION public.nutmegs_event_operation(text,uuid,uuid,text,integer) TO {}"
                    ).format(sql.Identifier(actor))
                )
                cur.execute(
                    sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(actor), sql.Literal(credential)
                    )
                )
                cur.execute(
                    sql.SQL("GRANT {} TO {}").format(
                        sql.Identifier(grants[0]), sql.Identifier(actor)
                    )
                )
                db = connection.settings_dict
                with psycopg.connect(
                    host=db["HOST"],
                    port=db["PORT"],
                    dbname=db["NAME"],
                    user=actor,
                    password=credential,
                ) as restricted:
                    record_view = restricted.execute(
                        "SELECT public.nutmegs_event_operation('inspect',%s,NULL,NULL,5)", (tenant,)
                    ).fetchone()[0]
                    self.assertEqual(record_view["backlog"]["dead"], 1)
                    denied = restricted.execute(
                        "SELECT public.nutmegs_event_operation('replay',%s,%s,'dependency-restored',5)",
                        (tenant, record),
                    ).fetchone()[0]
                    self.assertEqual(denied["status"], "denied")
                for role in grants:
                    cur.execute(
                        sql.SQL("GRANT {} TO {}").format(
                            sql.Identifier(role), sql.Identifier(actor)
                        )
                    )
                cur.execute(sql.SQL("SET SESSION AUTHORIZATION {}").format(sql.Identifier(actor)))
                cur.execute(
                    "SELECT has_table_privilege(session_user,'events_eventrecord','UPDATE')"
                )
                self.assertFalse(cur.fetchone()[0])
                output = StringIO()
                call_command("event_ops", "inspect", tenant=str(tenant), stdout=output)
                self.assertIn(str(record), output.getvalue())
                self.assertEqual(json.loads(output.getvalue())["backlog"]["dead"], 1)
                self.assertNotIn("frame", output.getvalue())
                self.assertNotIn("digest", output.getvalue())
                with self.assertRaisesRegex(CommandError, "denied"):
                    call_command(
                        "event_ops",
                        "replay",
                        record=record,
                        reason="dependency-restored",
                        tenant="global",
                    )
                call_command(
                    "event_ops",
                    "replay",
                    record=record,
                    reason="dependency-restored",
                    tenant=str(tenant),
                    stdout=output,
                )
                with self.assertRaisesRegex(CommandError, "ineligible"):
                    call_command(
                        "event_ops",
                        "replay",
                        record=record,
                        reason="dependency-restored",
                        tenant=str(tenant),
                    )
            finally:
                cur.execute("RESET SESSION AUTHORIZATION")
                cur.execute(
                    sql.SQL(
                        "REVOKE EXECUTE ON FUNCTION public.nutmegs_event_operation(text,uuid,uuid,text,integer) FROM {}"
                    ).format(sql.Identifier(actor))
                )
                for role in [actor, *grants]:
                    cur.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
        self.assertEqual(EventRecord.objects.get(pk=record).state, "pending")
        self.assertCountEqual(
            OperatorAudit.objects.filter(actor=actor).values_list("reason", flat=True),
            ["INSPECTED", "DENIED", "INSPECTED", "DENIED", "dependency-restored", "INELIGIBLE"],
        )
