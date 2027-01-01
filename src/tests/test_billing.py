import hashlib
import hmac
import json
import secrets
from dataclasses import replace
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from domains.billing import events
from domains.billing.checkout import checkout
from domains.billing.models import (
    CheckoutIntent,
    Kind,
    LedgerEntry,
    ProviderBillingEvent,
    Reason,
    Reconciliation,
    State,
)
from domains.billing.provider import Fact, Gateway, Hosted, Merchant, Notice, Signed, Unavailable
from domains.commerce import products
from domains.commerce.authority import Operator
from domains.commerce.models import CommerceAudit, Interval, Status, Subscription
from tests.test_access import AccessFixture
from tests.test_public_accounts import parallel


class FixtureProvider:
    """Synthetic signed envelope and separate authoritative history. No runtime registration."""

    def __init__(self):
        self.key = secrets.token_bytes()
        self.history = {}
        self.orders = {}
        self.reads = 0

    def checkout(self, order, *, timeout):
        assert not connection.in_atomic_block and 0 < timeout <= 3
        current = self.orders.setdefault(order.reference, order)
        assert current == order
        return Hosted(
            order, "https://pay.example.test/session", timezone.now() + timedelta(minutes=5)
        )

    def sign(self, notice, *, when=None):
        body = json.dumps(
            {
                "merchant": str(notice.merchant),
                "reference": str(notice.reference),
                "event": str(notice.event),
                "kind": notice.kind.value,
                "at": (when or timezone.now()).isoformat(),
                "private": "sensitive-fixture",
            }
        ).encode()
        return body, hmac.digest(self.key, body, "sha256").hex()

    def verify(self, body, signature):
        if not hmac.compare_digest(hmac.digest(self.key, body, "sha256").hex(), signature):
            raise ValueError("sensitive-fixture")
        payload = json.loads(body)
        return Signed(
            Notice(
                UUID(payload["merchant"]),
                UUID(payload["reference"]),
                UUID(payload["event"]),
                Kind(payload["kind"]),
            ),
            datetime.fromisoformat(payload["at"]),
        )

    def read(self, notice, *, timeout):
        assert not connection.in_atomic_block and 0 < timeout <= 3
        self.reads += 1
        return self.history[notice.event]


class BillingTests(AccessFixture):
    def setUp(self):
        super().setUp()
        self.token = replace(self.token, scopes=self.token.scopes | {"listener.billing"})
        self.merchant = Merchant("fixture", uuid4(), self.tenant, "pay.example.test")
        self.provider = FixtureProvider()
        self.gateway = Gateway(self.merchant, self.provider)
        self.key = uuid4()
        self.order = self.open(key=self.key).order
        self.agreement = uuid4()

    def open(self, *, key=None, price=None):
        return checkout(self.listener, self.gateway, price or self.month.pk, key=key or uuid4())

    def fact(self, kind=Kind.PAID, sequence=1, **changes):
        notice = Notice(self.merchant.account, self.order.reference, uuid4(), kind)
        return replace(
            Fact(
                notice,
                self.order,
                self.agreement,
                uuid4(),
                sequence,
                self.order.amount_minor if kind == Kind.PAID else 0,
                self.start,
                self.end,
            ),
            **changes,
        )

    def deliver(self, fact):
        self.provider.history[fact.notice.event] = fact
        return events.receive(self.gateway, *self.provider.sign(fact.notice))

    def applied(self, fact):
        self.assertEqual(self.deliver(fact), State.APPLIED)

    def subscription(self):
        return Subscription.objects.get(source_id=self.order.reference)

    def test_reservation_does_not_grant_and_cannot_be_retargeted(self):
        self.assertEqual(self.open(key=self.key).order, self.order)
        self.assertEqual(len(self.provider.orders), 1)
        self.assertEqual(CheckoutIntent.objects.get().user_id, self.buyer)
        self.assertNotIn("https", repr(self.open(key=self.key)))
        self.assertFalse(Subscription.objects.exists())
        with self.assertRaises(ValidationError):
            self.open(key=self.key, price=self.price(self.offer("other")).pk)
        self.token = replace(self.token, scopes=frozenset({"listener.membership"}))
        with self.assertRaises(PermissionDenied):
            self.open()
        self.assertEqual(CheckoutIntent.objects.count(), 1)

    def test_recheck_listener_and_product_before_return(self):
        def revoked(order, *, timeout):
            self.token = replace(self.token, scopes=frozenset())
            return hosted

        hosted = self.open()
        with patch.object(self.provider, "checkout", revoked), self.assertRaises(PermissionDenied):
            self.open()
        self.token = replace(self.token, scopes=frozenset({"listener.billing"}))
        products.retire(self.admin, self.fan.pk, key=uuid4())
        with self.assertRaises(PermissionDenied):
            self.open(key=self.key)

    def test_timeout_redaction_and_stable_retry(self):
        with patch.object(self.provider, "checkout", side_effect=TimeoutError("sensitive-fixture")):
            with self.assertRaises(Unavailable) as failure:
                self.open(key=self.key)
        self.assertIsNone(failure.exception.__context__)
        self.assertNotIn("sensitive-fixture", str(failure.exception))
        self.assertEqual(self.open(key=self.key).order, self.order)
        with transaction.atomic(), self.assertRaises(RuntimeError):
            self.open()
        with (
            patch("domains.billing.provider.monotonic", side_effect=[0, 4]),
            self.assertRaises(Unavailable),
        ):
            self.open(key=self.key)

    def test_reject_invalid_origin_deadline_and_wrong_order(self):
        hosted = self.open(key=self.key)
        for change in (
            {"url": "http://pay.example.test/checkout"},
            {"url": "https://pay.example.test@foreign.test/"},
            {"url": "https://pay.example.test//elsewhere"},
            {"order": replace(self.order, customer=uuid4())},
            {"expires": self.start},
        ):
            with (
                patch.object(self.provider, "checkout", return_value=replace(hosted, **change)),
                self.assertRaises(Unavailable),
            ):
                self.open(key=self.key)

    def test_checkout_rate_limit_allows_retry(self):
        for _ in range(4):
            self.open()
        with self.assertRaises(ValidationError):
            self.open()
        self.assertEqual(self.open(key=self.key).order, self.order)

    def test_signature_exact_bytes_future_stale_wrong_merchant_and_limits(self):
        notice = self.fact().notice
        body, signature = self.provider.sign(notice)
        with self.assertLogs("domains.billing", "WARNING") as denied:
            for payload, supplied in (
                (body + b" ", signature),
                (body, ""),
                (body, "wrong"),
                (b"x" * 65537, signature),
                self.provider.sign(notice, when=self.start),
                self.provider.sign(notice, when=self.end),
                self.provider.sign(replace(notice, merchant=uuid4())),
                self.provider.sign(replace(notice, reference=uuid4())),
                self.provider.sign(replace(notice, event=UUID(int=0))),
            ):
                with self.assertRaises(PermissionDenied):
                    events.receive(self.gateway, payload, supplied)
        self.assertTrue(all(r.getMessage() == "Billing operation denied" for r in denied.records))
        self.assertTrue(all(r.event == "billing_denied" for r in denied.records))
        self.assertFalse(ProviderBillingEvent.objects.exists())
        self.assertEqual(self.provider.reads, 0)

    def test_replay_identity_body_and_independent_payment_duplicate(self):
        paid = self.fact()
        body, signature = self.provider.sign(paid.notice)
        self.provider.history[paid.notice.event] = paid
        with self.assertNoLogs("domains.billing"):
            for _ in range(2):
                self.assertEqual(events.receive(self.gateway, body, signature), State.APPLIED)
        self.assertEqual(self.provider.reads, 1)
        event = ProviderBillingEvent.objects.get()
        self.assertEqual(event.payload_hash, hashlib.sha256(body).hexdigest())
        self.assertEqual(event.attempt_count, 1)
        self.assertNotIn("sensitive-fixture", str(vars(event)))
        self.assertNotIn(signature, str(vars(event)))
        with self.assertRaises(PermissionDenied):
            events.receive(
                self.gateway, *self.provider.sign(replace(paid.notice, kind=Kind.CANCEL))
            )
        new = replace(paid, notice=replace(paid.notice, event=uuid4()))
        self.assertEqual(self.deliver(new), State.DUPLICATE)
        self.assertEqual(LedgerEntry.objects.count(), 1)
        self.assertEqual(self.subscription().version, 1)
        self.assertEqual(CommerceAudit.objects.filter(actor_id=self.order.reference).count(), 1)

    def test_readback_mismatches_hold_without_grant(self):
        for change in (
            {"order": replace(self.order, customer=uuid4())},
            {"order": replace(self.order, merchant=uuid4())},
            {"order": replace(self.order, price=uuid4())},
            {"order": replace(self.order, currency="USD")},
            {"order": replace(self.order, reference=uuid4())},
            {"amount_minor": 125.0},
            {"amount_minor": True},
            {"amount_minor": 12501},
            {"agreement": UUID(int=0)},
            {"end": self.start},
            {"sequence": True},
        ):
            self.assertEqual(self.deliver(self.fact(**change)), State.HELD)
        self.assertFalse(Subscription.objects.exists())
        self.assertFalse(LedgerEntry.objects.exists())

    def test_scoped_retry_after_outage(self):
        item = self.publish(self.draft())
        paid = self.fact()
        with (
            patch.object(self.provider, "read", side_effect=TimeoutError("sensitive-fixture")),
            self.assertNoLogs("domains.billing"),
        ):
            self.assertEqual(self.deliver(paid), State.HELD)
        self.assertFalse(self.access(item).allowed)
        held = ProviderBillingEvent.objects.get()
        self.assertEqual(held.last_error, Reason.UNAVAILABLE)
        self.assertFalse(held.processed_at)
        with self.assertRaises(PermissionDenied):
            events.reconcile(Operator(self.away.pk, self.other), self.gateway, paid.notice)
        with self.assertRaises(PermissionDenied):
            events.reconcile(
                self.admin,
                Gateway(replace(self.merchant, account=uuid4()), self.provider),
                paid.notice,
            )
        self.assertEqual(events.reconcile(self.admin, self.gateway, paid.notice), State.APPLIED)
        self.assertTrue(self.access(item).allowed)
        held.refresh_from_db()
        self.assertEqual(held.attempt_count, 2)
        self.assertEqual(held.last_error, "")
        self.assertIsNotNone(held.processed_at)
        self.assertEqual(Reconciliation.objects.get().actor_id, self.owner.subject)

    def test_gap_missing_event_recovery_and_stale_sequence(self):
        paid = self.fact()
        later = self.fact(Kind.CANCEL, 2)
        self.assertEqual(self.deliver(later), State.HELD)
        self.assertEqual(ProviderBillingEvent.objects.get().last_error, Reason.SEQUENCE)
        self.assertFalse(Subscription.objects.exists())
        with self.assertRaises(Unavailable):
            events.reconcile(self.admin, self.gateway, paid.notice)
        self.assertEqual(ProviderBillingEvent.objects.count(), 1)
        self.provider.history[paid.notice.event] = paid
        self.assertEqual(events.reconcile(self.admin, self.gateway, paid.notice), State.APPLIED)
        self.assertTrue(
            ProviderBillingEvent.objects.get(external_event_id=paid.notice.event).recovered
        )
        self.assertEqual(events.reconcile(self.admin, self.gateway, later.notice), State.APPLIED)
        self.assertEqual(self.deliver(self.fact()), State.HELD)
        self.assertEqual(self.subscription().status, Status.CANCELED)
        self.assertEqual(LedgerEntry.objects.count(), 2)

    def test_manual_readback_must_match_and_actor_must_remain_authorized(self):
        notice = self.fact().notice
        self.provider.history[notice.event] = self.fact()
        with self.assertRaises(PermissionDenied):
            events.reconcile(self.admin, self.gateway, notice)
        with (
            patch.object(Operator, "check", side_effect=[self.owner.subject, PermissionDenied]),
            self.assertRaises(PermissionDenied),
        ):
            events.reconcile(self.admin, self.gateway, notice)
        self.assertFalse(ProviderBillingEvent.objects.exists())

    def test_rollback_between_ledger_and_membership(self):
        paid = self.fact()
        with patch(
            "domains.billing.settlement.memberships.apply_period",
            side_effect=ValidationError("denied"),
        ):
            self.assertEqual(self.deliver(paid), State.HELD)
        self.assertFalse(LedgerEntry.objects.exists())
        self.assertFalse(Subscription.objects.exists())
        self.assertEqual(events.reconcile(self.admin, self.gateway, paid.notice), State.APPLIED)
        self.assertEqual(LedgerEntry.objects.count(), 1)

    def test_trial_conversion_renew_and_agreement_substitution(self):
        item = self.publish(self.draft())
        self.applied(self.fact(Kind.TRIAL))
        self.assertEqual(self.access(item).reason, "trialing")
        self.applied(self.fact(sequence=2))
        self.assertEqual(self.access(item).reason, "active")
        renewal = self.fact(sequence=3, end=self.end + timedelta(days=30))
        self.assertEqual(self.deliver(replace(renewal, agreement=uuid4())), State.HELD)
        self.applied(replace(renewal, notice=replace(renewal.notice, event=uuid4())))
        self.assertEqual(self.subscription().end, renewal.end)
        self.assertEqual(events.totals(self.admin, self.merchant), {"NGN": (2, 25000)})

    def test_first_failure_is_pending_and_cannot_extend_paid_access(self):
        self.applied(self.fact(Kind.FAILED))
        self.assertEqual(self.subscription().status, Status.PENDING)
        self.applied(self.fact(sequence=2))
        self.assertEqual(self.deliver(self.fact(Kind.FAILED, 3)), State.HELD)
        self.assertEqual(self.subscription().status, Status.ACTIVE)

    def test_past_due_grace_expiration_and_no_terminal_revival(self):
        item = self.publish(self.draft())
        ended = self.now - timedelta(minutes=1)
        self.applied(self.fact(end=ended))
        self.assertFalse(self.access(item).allowed)
        self.applied(self.fact(Kind.FAILED, 2, end=ended, grace_until=self.end))
        self.assertEqual(self.access(item).reason, "grace")
        self.assertEqual(self.deliver(self.fact(Kind.EXPIRE, 3, end=ended)), State.HELD)
        self.applied(self.fact(Kind.FAILED, 3, end=ended))
        self.assertFalse(self.access(item).allowed)
        self.applied(self.fact(Kind.EXPIRE, 4, end=ended))
        self.assertEqual(self.subscription().status, Status.EXPIRED)
        self.assertEqual(self.deliver(self.fact(sequence=5)), State.HELD)
        self.assertFalse(self.access(item).allowed)

    def test_scheduled_cancellation_preserves_paid_through_and_resume(self):
        item = self.publish(self.draft())
        self.applied(self.fact())
        self.applied(self.fact(Kind.CANCEL_AT_END, 2))
        self.assertTrue(self.subscription().cancel_at_end)
        self.assertTrue(self.access(item).allowed)
        self.assertEqual(
            self.deliver(self.fact(sequence=3, end=self.end + timedelta(days=1))), State.HELD
        )
        self.applied(self.fact(Kind.RESUME, 3))
        self.assertFalse(self.subscription().cancel_at_end)
        self.applied(self.fact(Kind.CANCEL, 4))
        self.assertFalse(self.access(item).allowed)

    def test_upgrade_and_downgrade_preserve_each_purchased_price(self):
        higher = self.price(self.offer("higher", includes=self.fan.pk))
        self.applied(self.fact())
        for price in (higher, self.month):
            self.applied(self.fact(Kind.CANCEL, 2))
            self.order = self.open(price=price.pk).order
            self.agreement = uuid4()
            self.applied(self.fact())
            self.assertEqual(self.subscription().price_id, price.pk)
        self.assertEqual(Subscription.objects.filter(status=Status.CANCELED).count(), 2)
        self.assertEqual(Subscription.objects.filter(status=Status.ACTIVE).count(), 1)

    def test_refund_duplicates_partial_balance_and_revocation(self):
        item = self.publish(self.draft())
        payment = self.fact()
        self.applied(payment)
        partial = self.fact(Kind.REFUND, 2, original=payment.operation, amount_minor=2500)
        self.applied(partial)
        self.assertTrue(self.access(item).allowed)
        replay = replace(partial, notice=replace(partial.notice, event=uuid4()))
        self.assertEqual(self.deliver(replay), State.DUPLICATE)
        self.assertEqual(events.totals(self.admin, self.merchant), {"NGN": (2, 10000)})
        self.assertEqual(
            self.deliver(self.fact(Kind.REFUND, 3, original=payment.operation, amount_minor=10001)),
            State.HELD,
        )
        self.applied(self.fact(Kind.REFUND, 3, original=payment.operation, amount_minor=10000))
        self.assertFalse(self.access(item).allowed)
        self.assertEqual(events.totals(self.admin, self.merchant), {"NGN": (3, 0)})

    def test_old_refund_never_closes_renewal_and_current_dispute_does(self):
        first = self.fact()
        renewal = self.fact(sequence=2, end=self.end + timedelta(days=30))
        self.applied(first)
        self.applied(renewal)
        self.applied(self.fact(Kind.REFUND, 3, original=first.operation, amount_minor=12500))
        self.assertEqual(self.subscription().status, Status.ACTIVE)
        self.applied(self.fact(Kind.CHARGEBACK, 4, original=renewal.operation, amount_minor=500))
        self.assertEqual(self.subscription().status, Status.CANCELED)
        self.assertEqual(events.totals(self.admin, self.merchant), {"NGN": (4, 12000)})

    def test_foreign_payment_and_reused_agreement_never_settle(self):
        first = self.fact()
        self.applied(first)
        self.order = self.open().order
        self.assertEqual(self.deliver(self.fact()), State.HELD)
        self.agreement = uuid4()
        self.applied(self.fact())
        self.assertEqual(
            self.deliver(self.fact(Kind.REFUND, 2, original=first.operation, amount_minor=12500)),
            State.HELD,
        )
        self.assertEqual(self.subscription().status, Status.ACTIVE)

    def test_concurrent_payment_and_refund_duplicates(self):
        payment = self.fact()
        for fact in (
            payment,
            self.fact(Kind.REFUND, 2, original=payment.operation, amount_minor=12500),
        ):
            repeat = replace(fact, notice=replace(fact.notice, event=uuid4()))
            results = parallel(lambda: self.deliver(fact), lambda: self.deliver(repeat))
            self.assertCountEqual(results, [State.APPLIED, State.DUPLICATE])
        self.assertEqual(self.subscription().version, 2)
        self.assertEqual(events.totals(self.admin, self.merchant), {"NGN": (2, 0)})

    def test_readback_totals_are_bounded_scoped_and_currency_separated(self):
        self.applied(self.fact())
        price = products.price(
            self.admin, self.fan.pk, "yen", 950, "JPY", Interval.MONTH, key=uuid4()
        )
        self.order = self.open(price=price.pk).order
        self.agreement = uuid4()
        self.applied(self.fact())
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(
                events.totals(self.admin, self.merchant), {"JPY": (1, 950), "NGN": (1, 12500)}
            )
        self.assertLessEqual(len(queries), 12)
        self.assertEqual(events.totals(self.admin, replace(self.merchant, account=uuid4())), {})
        with self.assertRaises(PermissionDenied):
            events.totals(Operator(self.away.pk, self.other), self.merchant)

    def test_immutable_history_and_populated_rollback_guard(self):
        self.applied(self.fact())
        for rows, changes in (
            (CheckoutIntent.objects.all(), {"customer": uuid4()}),
            (ProviderBillingEvent.objects.all(), {"payload_hash": "0" * 64}),
            (LedgerEntry.objects.all(), {"amount_minor": 1}),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                rows.update(**changes)
        with self.assertRaisesRegex(DatabaseError, "Preserve populated billing"):
            MigrationExecutor(connection).migrate([("billing", None)])
        self.assertEqual(LedgerEntry.objects.count(), 1)

    def test_interruption_after_receipt_is_recoverable_without_payload(self):
        paid = self.fact()
        with (
            patch("domains.billing.events._read", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self.deliver(paid)
        self.assertEqual(ProviderBillingEvent.objects.get().status, State.RECEIVED)
        self.assertFalse(LedgerEntry.objects.exists())
        page = events.pending(self.admin, self.merchant)
        self.assertEqual(page, [paid.notice])
        self.assertEqual(events.pending(self.admin, self.merchant, after=page[0].event), [])
        self.assertEqual(events.pending(self.admin, replace(self.merchant, account=uuid4())), [])
        with self.assertRaises(ValidationError):
            events.pending(self.admin, self.merchant, limit=51)
        with self.assertRaises(PermissionDenied):
            events.pending(Operator(self.away.pk, self.other), self.merchant)
        with patch.object(self.provider, "read", side_effect=TimeoutError):
            self.assertEqual(events.reconcile(self.admin, self.gateway, page[0]), State.HELD)
        self.assertEqual(events.reconcile(self.admin, self.gateway, page[0]), State.APPLIED)
        self.assertEqual(events.pending(self.admin, self.merchant), [])
        self.assertEqual(ProviderBillingEvent.objects.get().attempt_count, 2)

    def test_concurrent_delivery_of_same_envelope_is_read_once(self):
        paid = self.fact()
        self.provider.history[paid.notice.event] = paid
        args = self.provider.sign(paid.notice)

        def deliver():
            return events.receive(self.gateway, *args)

        results = parallel(deliver, deliver)
        self.assertIn(State.APPLIED, results)
        self.assertEqual(self.provider.reads, 1)
        self.assertEqual(ProviderBillingEvent.objects.count(), 1)
        self.assertEqual(LedgerEntry.objects.count(), 1)

    def test_reconciliation_rejects_retargeted_processed_event(self):
        paid = self.fact()
        self.applied(paid)
        self.assertEqual(events.reconcile(self.admin, self.gateway, paid.notice), State.APPLIED)
        self.provider.history[paid.notice.event] = replace(paid, operation=uuid4())
        with self.assertRaises(PermissionDenied):
            events.reconcile(self.admin, self.gateway, paid.notice)
        self.assertEqual(LedgerEntry.objects.count(), 1)


class BillingSchemaTests(TransactionTestCase):
    def test_empty_rollback_and_reapply(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("billing", None)])
        self.assertNotIn("billing_checkoutintent", connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        self.assertFalse(CheckoutIntent.objects.exists())
