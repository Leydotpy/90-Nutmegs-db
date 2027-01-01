from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from domains.commerce import memberships, products
from domains.commerce.authority import Operator
from domains.commerce.memberships import Award, VerifiedPeriod, apply_period
from domains.commerce.models import (
    Action,
    CommerceAudit,
    EntitlementGrant,
    Interval,
    Plan,
    PlanBenefit,
    Price,
    Source,
    Status,
    Subscription,
)
from domains.commerce.products import Benefit
from domains.content.commands import Conflict
from domains.creators.authority import Capability
from domains.creators.models import Role
from tests.test_creators import CreatorFixture
from tests.test_public_accounts import parallel


class CommerceFixture(CreatorFixture):
    def setUp(self):
        super().setUp()
        self.admin = Operator(self.tenant, self.owner)
        self.buyer = self.other.subject
        self.channel = self.show()
        self.now = timezone.now()
        self.start = self.now - timedelta(days=1)
        self.end = self.now + timedelta(days=1)
        self.fan = self.offer("fan")
        self.month = self.price(self.fan)

    def offer(self, code, *actions, includes=None, network=None):
        return products.offer(
            self.admin,
            code,
            code.title(),
            tuple(
                Benefit(a, None if network else self.channel.pk, network)
                for a in actions or (Action.STREAM,)
            ),
            includes=includes,
            key=uuid4(),
        )

    def price(self, plan):
        return products.price(
            self.admin, plan.pk, plan.code + "_month", 12500, "NGN", Interval.MONTH, key=uuid4()
        )

    def period(self, **changes):
        period = VerifiedPeriod(
            uuid4(), uuid4(), 1, self.buyer, self.month.pk, Status.ACTIVE, self.start, self.end
        )
        return replace(period, **changes)

    def award(self, item, action=Action.STREAM, **changes):
        row = Award(
            self.buyer, self.channel.id, item.id, action, Source.GIFT, uuid4(), self.start, self.end
        )
        return replace(row, **changes)


class CommercialTests(CommerceFixture):
    def test_money_is_explicit_and_immutable(self):
        for value in (-1, True, 1.5, "5", 2**63):
            with self.assertRaises(ValidationError):
                products.price(
                    self.admin, self.fan.pk, "bad", value, "NGN", Interval.MONTH, key=uuid4()
                )
        for currency in ("usd", "ZZZ"):
            with self.assertRaises(ValidationError):
                products.price(
                    self.admin, self.fan.pk, "bad", 1, currency, Interval.YEAR, key=uuid4()
                )
        key = uuid4()
        args = (self.admin, self.fan.pk, "us_annual", 9999, "USD", Interval.YEAR)
        first = products.price(*args, key=key)
        self.assertEqual(first, products.price(*args, key=key))
        with self.assertRaises(Conflict):
            products.price(*args[:3], 0, "USD", Interval.YEAR, key=key)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Price.objects.filter(pk=first.pk).update(amount_minor=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Plan.objects.filter(pk=self.fan.pk).update(code="other")
        self.assertEqual(self.fan.prices.count(), 2)

    def test_db_rejects_invalid_terms_and_unscoped_benefits(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Price.objects.create(
                plan=self.fan, code="wrong", currency="XXX", amount_minor=10, interval="year"
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            PlanBenefit.objects.create(plan=self.fan, action=Action.STREAM)
        with self.assertRaises(ValidationError):
            self.offer("Bad Name")
        with self.assertRaises(ValidationError):
            self.offer("repeat", Action.STREAM, Action.STREAM)

    def test_scope_and_fresh_commercial_authority(self):
        admin, _ = self.member(Role.ADMIN)
        for operator in (
            Operator(self.tenant, admin),
            Operator(self.away.pk, self.other),
            Operator(None, self.owner),
        ):
            with self.assertRaises(PermissionDenied):
                products.retire(operator, self.fan.pk, key=uuid4())
        proof = self.proofs[self.owner.grant_id]
        for change in ({"scopes": proof.scopes - {Capability.COMMERCE}}, {"proved_at": self.start}):
            self.proofs[self.owner.grant_id] = replace(proof, **change)
            with self.assertRaises(PermissionDenied):
                self.price(self.fan)

    def test_price_retirement_preserves_subscription_and_blocks_new_sales(self):
        period = self.period()
        accepted = apply_period(period)
        products.retire(self.admin, self.fan.pk, price_id=self.month.pk, key=uuid4())
        self.assertEqual(accepted, apply_period(period))
        self.assertEqual(accepted.price.amount_minor, 12500)
        with self.assertRaisesRegex(Conflict, "product_retired"):
            apply_period(self.period())

    def test_concurrent_first_delivery_and_changed_replay(self):
        event = self.period()
        results = parallel(lambda: apply_period(event).pk, lambda: apply_period(event).pk)
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertEqual(CommerceAudit.objects.filter(object_id=results[0]).count(), 1)
        with self.assertRaisesRegex(Conflict, "idempotency_conflict"):
            apply_period(replace(event, end=self.end + timedelta(days=1)))

    def test_only_one_competing_period_can_win(self):
        period = self.period()
        row = apply_period(period)

        def change(status):
            try:
                apply_period(replace(period, evidence=uuid4(), sequence=2, status=status))
                return True
            except Conflict:
                return False

        self.assertCountEqual(
            parallel(lambda: change(Status.PAUSED), lambda: change(Status.CANCELED)), [True, False]
        )
        self.assertEqual(CommerceAudit.objects.filter(object_id=row.pk).count(), 2)

    def test_stale_gap_reassignment_and_terminal_transition(self):
        period = self.period()
        row = apply_period(period)
        for changes in (
            {"sequence": 3},
            {"sequence": 1},
            {"user": self.owner.subject},
            {"status": Status.TRIALING},
            {"end": self.now},
        ):
            values = {"sequence": 2, **changes}
            with self.assertRaises(Conflict):
                apply_period(replace(period, evidence=uuid4(), **values))
        apply_period(replace(period, evidence=uuid4(), sequence=2, status=Status.CANCELED))
        with self.assertRaisesRegex(Conflict, "invalid_transition"):
            apply_period(replace(period, evidence=uuid4(), sequence=3))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Subscription.objects.filter(pk=row.id).update(status=Status.ACTIVE, version=3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CommerceAudit.objects.all().delete()

    def test_period_and_grace_invariants(self):
        for changes in (
            {"end": self.start},
            {"start": self.start.replace(tzinfo=None)},
            {"grace_until": self.end},
            {"status": Status.PENDING, "cancel_at_end": True},
        ):
            with self.assertRaises(ValidationError):
                apply_period(self.period(**changes))
        with self.assertRaises(Conflict):
            apply_period(self.period(status=Status.PAST_DUE))

    def test_grant_retry_revoke_and_immutable_history(self):
        item = self.episode(self.channel)
        key = uuid4()
        award = self.award(item)
        row = memberships.grant(self.admin, award, key=key)
        self.assertEqual(row, memberships.grant(self.admin, award, key=key))
        with self.assertRaises(Conflict):
            memberships.grant(self.admin, award, key=uuid4())
        with self.assertRaises(PermissionDenied):
            memberships.revoke(
                Operator(self.away.pk, self.other), self.channel.pk, row.pk, "refund", key=uuid4()
            )
        revoke_key = uuid4()
        for _ in range(2):
            memberships.revoke(self.admin, self.channel.pk, row.pk, "refund", key=revoke_key)
        with self.assertRaises(IntegrityError), transaction.atomic():
            EntitlementGrant.objects.filter(pk=row.id).update(revoked_at=None, revoked_reason="")
        self.assertEqual(CommerceAudit.objects.filter(object_id=row.id).count(), 2)

    def test_manual_grant_cannot_certify_settlement_or_reward_issuer(self):
        item = self.episode(self.channel)
        for changes in (
            {"user": self.owner.subject},
            {"source": Source.PURCHASE},
            {"source": Source.MIGRATION},
        ):
            with self.assertRaises(PermissionDenied):
                memberships.grant(self.admin, self.award(item, **changes), key=uuid4())
        self.assertFalse(EntitlementGrant.objects.exists())


class CommerceSchemaTests(TransactionTestCase):
    def test_empty_reverse_reapply_and_populated_refusal(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("commerce", None)])
        self.assertNotIn("commerce_plan", connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        Plan.objects.create(code="preserve", name="Stored")
        with self.assertRaisesRegex(DatabaseError, "Preserve populated commerce"):
            MigrationExecutor(connection).migrate([("commerce", None)])
        self.assertTrue(Plan.objects.exists())
