from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext

from api.v1 import creators as studio
from config.publish_catalogue import run
from domains.commerce import memberships, products
from domains.commerce.memberships import apply_period
from domains.commerce.models import Action, Status
from domains.commerce.policy import Access, AccessPolicy, Eligibility, Gate, Listener, Resource
from domains.content.commands import Conflict, EpisodeDraft
from domains.content.models import EditorialTopic, Episode, State, Visibility
from domains.content.services import Target
from domains.creators import editorial, networks
from domains.creators.models import Role
from domains.identity.models import StatusAction, User
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator
from tests.test_commerce import CommerceFixture
from tests.test_media import ART, AUDIO


class AccessFixture(CommerceFixture):
    def setUp(self):
        super().setUp()
        self.publisher, _ = self.member(Role.PUBLISHER)
        show = self.channel
        row = self.approve(show, self.upload(show, ART))
        self.channel = editorial.publish(self.publisher, self.tenant, Target.of(show), row.pk)
        self.token = Access(
            self.buyer,
            uuid4(),
            settings.AUTH_ISSUER,
            "90nutmegs-web",
            "https://api.example.invalid/listener",
            frozenset("listener." + a.value for a in Action) | {"listener.membership"},
            self.now + timedelta(minutes=5),
        )
        self.listener = Listener(
            self.buyer, self.token.grant, self.token.audience, lambda key: self.token
        )

    def draft(self, slug="preview", policy=Visibility.MEMBERS, **changes):
        values = {
            "visibility": policy,
            "premium_available_at": self.start,
            "public_available_at": None,
            **changes,
        }
        return self.episode(self.channel, slug, **values)

    def publish(self, item, spec=AUDIO, *, when=None):
        self.master = self.upload(item, spec)
        review = self.approve(item, self.master)
        body = {"review": review.pk}
        if when:
            body.update(when=when.isoformat(), zone="UTC")
        studio.publish(
            self.publisher,
            self.tenant,
            Target.of(item),
            body,
            if_match=studio.etag(item.pk, item.version),
        )
        return Episode.objects.get(pk=item.id)

    def resource(self, item):
        return Resource(self.tenant, self.channel.id, item.id)

    def access(self, item, action=Action.STREAM, *, gate=None):
        return AccessPolicy.evaluate(self.listener, self.resource(item), action, gate=gate)

    def permit(self, item, action, **changes):
        target = uuid4()
        permit = Eligibility(
            self.buyer,
            self.resource(item),
            action,
            target,
            self.token.audience,
            self.now + timedelta(minutes=3),
        )
        return Gate(target, lambda *args: replace(permit, **changes))

    def subscribe(self, plan, **changes):
        period = self.period(price=self.price(plan).pk, **changes)
        return apply_period(period)

    def bind(self, item, plan):
        products.require_plan(self.admin, Target.of(item), plan.id, key=uuid4())


class PolicyTests(AccessFixture):
    def test_public_guest_free_and_paid_guest(self):
        public = self.publish(self.episode(self.channel, "open"))
        paid = self.publish(self.draft())
        for viewer in (None, self.listener):
            for action in (Action.STREAM, Action.METADATA):
                self.assertEqual(
                    AccessPolicy.evaluate(viewer, self.resource(public), action).reason, "public"
                )
            for action in (Action.STREAM, Action.DOWNLOAD, Action.TRANSCRIPT, Action.CLIP):
                self.assertFalse(AccessPolicy.evaluate(viewer, self.resource(paid), action).allowed)
        self.assertEqual(self.access(paid).reason, "subscription_required")
        self.assertEqual(
            AccessPolicy.evaluate(None, self.resource(paid), Action.STREAM).reason, "login_required"
        )
        self.assertFalse(self.access(public, Action.DOWNLOAD).allowed)
        self.assertFalse(self.access(public, Action.AD_FREE).allowed)

    def test_plan_rule_must_cover_current_revision_and_same_show(self):
        item = self.draft(policy=Visibility.PLAN)
        review = self.approve(item, self.upload(item))
        with self.assertRaisesRegex(Conflict, "plan_rule_unavailable"):
            studio.publish(
                self.publisher,
                self.tenant,
                Target.of(item),
                {"review": review.id},
                if_match=studio.etag(item.id, 1),
            )
        self.bind(item, self.fan)
        with self.assertRaisesRegex(Conflict, "edit_draft_first"):
            self.bind(item, self.fan)
        updated = editorial.edit(
            self.owner,
            self.tenant,
            Target.of(item),
            EpisodeDraft(
                self.channel.id,
                item.slug,
                "New",
                Visibility.PLAN,
                description="New draft",
                duration_ms=1250,
                premium_available_at=self.start,
            ),
        )
        with self.assertRaisesRegex(Conflict, "plan_rule_unavailable"):
            self.publish(updated)
        other = self.show("unrelated")
        with self.assertRaises(Conflict):
            self.bind(
                self.episode(
                    other,
                    visibility=Visibility.PLAN,
                    public_available_at=None,
                    premium_available_at=self.start,
                ),
                self.fan,
            )

    def test_fan_pro_and_explicit_upgrade(self):
        pro = self.offer("pro", includes=self.fan.pk)
        fan_item = self.draft("first", Visibility.PLAN)
        pro_item = self.draft("second", Visibility.PLAN)
        self.bind(fan_item, self.fan)
        self.bind(pro_item, pro)
        fan_item, pro_item = self.publish(fan_item), self.publish(pro_item)
        event = self.period()
        apply_period(event)
        self.assertTrue(self.access(fan_item).allowed)
        decision = self.access(pro_item)
        self.assertEqual((decision.allowed, decision.required_plan), (False, "pro"))
        apply_period(replace(event, sequence=2, evidence=uuid4(), status=Status.CANCELED))
        self.subscribe(pro)
        self.assertTrue(self.access(fan_item).allowed)
        self.assertTrue(self.access(pro_item).allowed)

    def test_trial_pause_renewal_and_cancel_at_period_end(self):
        item = self.publish(self.draft())
        deadline = self.now + timedelta(seconds=45)
        event = self.period(status=Status.TRIALING, end=deadline)
        apply_period(event)
        self.assertEqual(self.access(item).reason, "trialing")
        apply_period(replace(event, status=Status.PAUSED, evidence=uuid4(), sequence=2))
        self.assertFalse(self.access(item).allowed)
        renewed = replace(
            event,
            status=Status.ACTIVE,
            end=deadline + timedelta(seconds=20),
            evidence=uuid4(),
            sequence=3,
            cancel_at_end=True,
        )
        apply_period(renewed)
        self.assertTrue(self.access(item).allowed)
        self.assertEqual(self.access(item).expires_at, renewed.end)
        with patch("django.utils.timezone.now", return_value=renewed.end):
            self.assertEqual(self.access(item).reason, "expired")
        apply_period(
            replace(
                renewed, evidence=uuid4(), sequence=4, status=Status.CANCELED, cancel_at_end=False
            )
        )
        self.assertFalse(self.access(item).allowed)

    def test_past_due_requires_bounded_grace(self):
        item = self.publish(self.draft())
        event = self.period(end=self.now)
        apply_period(event)
        self.assertFalse(self.access(item).allowed)
        overdue = replace(event, sequence=2, evidence=uuid4(), status=Status.PAST_DUE)
        apply_period(overdue)
        self.assertFalse(self.access(item).allowed)
        end = self.now + timedelta(minutes=1)
        apply_period(replace(overdue, sequence=3, evidence=uuid4(), grace_until=end))
        self.assertEqual(self.access(item).reason, "grace")
        with patch("django.utils.timezone.now", return_value=end):
            self.assertFalse(self.access(item).allowed)

    def test_pending_future_and_expired_period(self):
        item = self.publish(self.draft())
        first = self.period(status=Status.PENDING)
        apply_period(first)
        self.assertFalse(self.access(item).allowed)
        apply_period(replace(first, status=Status.EXPIRED, sequence=2, evidence=uuid4()))
        apply_period(self.period(start=self.now + timedelta(hours=1)))
        self.assertFalse(self.access(item).allowed)

    def test_direct_entitlement_revocation_expiry_and_separate_actions(self):
        item = self.publish(self.draft(policy=Visibility.ENTITLEMENT))
        apply_period(self.period())
        self.assertFalse(self.access(item).allowed)
        end = self.now + timedelta(minutes=1)
        award = self.award(item, end=end)
        row = memberships.grant(self.admin, award, key=uuid4())
        self.assertEqual(self.access(item).entitlement, row.pk)
        self.assertFalse(self.access(item, Action.TRANSCRIPT).allowed)
        with patch("django.utils.timezone.now", return_value=end):
            self.assertEqual(self.access(item).reason, "expired")
        memberships.revoke(self.admin, self.channel.pk, row.pk, "chargeback", key=uuid4())
        self.assertEqual(self.access(item).reason, "revoked")

    def test_early_window_preview_and_public_boundary(self):
        opening = self.now + timedelta(minutes=1)
        public = opening + timedelta(minutes=1)
        item = self.publish(
            self.draft(
                policy=Visibility.PUBLIC,
                premium_available_at=opening,
                public_available_at=public,
                preview_ms=500,
            )
        )
        apply_period(self.period())
        self.assertFalse(self.access(item).allowed)
        self.assertFalse(self.access(item, Action.PREVIEW).allowed)
        with patch("django.utils.timezone.now", return_value=opening):
            self.assertEqual(self.access(item).reason, "early_access_required")
            self.assertTrue(self.access(item, Action.PREVIEW).allowed)
            memberships.grant(self.admin, self.award(item, Action.EARLY), key=uuid4())
            self.assertEqual(self.access(item).expires_at, public)
            self.assertEqual(self.access(item).reason, "early_access")
        with patch("django.utils.timezone.now", return_value=public):
            self.assertEqual(
                AccessPolicy.evaluate(None, self.resource(item), Action.STREAM).reason, "public"
            )
            self.assertFalse(self.access(item, Action.EARLY).allowed)

    def test_tenant_audience_grant_and_live_account(self):
        item = self.publish(self.draft())
        apply_period(self.period())
        target = self.resource(item)
        for field in ("tenant", "episode", "show"):
            self.assertFalse(
                AccessPolicy.evaluate(
                    self.listener, replace(target, **{field: uuid4()}), Action.STREAM
                ).allowed
            )
        proof = self.token
        for change in (
            {"issuer": "wrong"},
            {"client": "90nutmegs-studio"},
            {"client": "90nutmegs-admin"},
            {"audience": "wrong"},
            {"grant": uuid4()},
            {"subject": uuid4()},
            {"scopes": frozenset({"openid"})},
            {"expires_at": self.now},
        ):
            self.token = replace(proof, **change)
            self.assertFalse(self.access(item).allowed)
        self.token = None
        self.assertFalse(self.access(item).allowed)
        self.token = proof
        self.assertTrue(
            set_account_status(
                actor=status_operator(), user_id=self.buyer, action=StatusAction.SUSPEND
            )
        )
        self.assertFalse(self.access(item).allowed)

    def test_creator_staff_and_category_have_no_implicit_paid_access(self):
        topic = EditorialTopic.objects.create(slug="premium", title="Premium")
        item = self.publish(self.draft(topic_id=topic.pk))
        User.objects.filter(pk=self.owner.subject).update(is_staff=True)
        self.token = replace(self.token, subject=self.owner.subject)
        self.listener = replace(self.listener, subject=self.owner.subject)
        self.assertFalse(self.access(item).allowed)
        self.assertFalse(self.access(item, Action.PREVIEW).allowed)

    def test_scoped_bundle_tracks_network_and_transfer(self):
        network = networks.create_network(self.owner, self.tenant, "League", key=uuid4())
        first = self.publish(self.draft())
        plan = self.offer("league", Action.STREAM, Action.TRANSCRIPT, network=network.id)
        self.subscribe(plan)
        self.assertFalse(self.access(first).allowed)
        networks.associate(self.owner, self.tenant, network.pk, self.channel.pk, 1, include=True)
        self.assertTrue(self.access(first).allowed)
        self.assertTrue(self.access(first, Action.TRANSCRIPT).allowed)
        self.assertFalse(self.access(first, Action.DOWNLOAD).allowed)
        networks.associate(self.owner, self.tenant, network.pk, self.channel.pk, 1, include=False)
        self.assertFalse(self.access(first).allowed)
        memberships.grant(self.admin, self.award(first), key=uuid4())
        offer = networks.propose(
            self.owner, self.tenant, self.channel.pk, 1, self.away.pk, key=uuid4()
        )
        networks.accept_transfer(self.other, self.away.pk, offer.pk, self.channel.pk, 1)
        self.assertFalse(self.access(first).allowed)
        new = replace(self.resource(first), tenant=self.away.pk)
        self.assertFalse(AccessPolicy.evaluate(self.listener, new, Action.STREAM).allowed)

    def test_schedule_revalidates_current_plan(self):
        item = self.draft(policy=Visibility.PLAN)
        self.bind(item, self.fan)
        when = self.now + timedelta(minutes=1)
        scheduled = self.publish(item, when=when)
        apply_period(self.period())
        self.assertFalse(self.access(scheduled).allowed)
        products.retire(self.admin, self.fan.id, key=uuid4())
        with patch("django.utils.timezone.now", return_value=when):
            self.assertEqual(run(), (0, 1))
        scheduled.refresh_from_db()
        self.assertEqual(scheduled.status, State.SCHEDULED)

    def test_separate_device_participation_and_sponsor_checks(self):
        item = self.publish(self.draft())
        actions = (Action.LIVE, Action.DOWNLOAD, Action.PARTICIPATE, Action.SPONSOR)
        self.subscribe(self.offer("bundle", *actions))
        for action in actions:
            self.assertFalse(self.access(item, action).allowed)
            gate = self.permit(item, action)
            self.assertTrue(self.access(item, action, gate=gate).allowed)
            for changes in ({"subject": uuid4()}, {"audience": "other"}, {"expires_at": self.now}):
                self.assertFalse(
                    self.access(item, action, gate=self.permit(item, action, **changes)).allowed
                )
        self.assertFalse(
            self.access(item, Action.SPONSOR, gate=self.permit(item, Action.LIVE)).allowed
        )
        self.assertFalse(
            self.access(item, Action.PARTICIPATE, gate=self.permit(item, Action.LIVE)).allowed
        )

    def test_no_credit_from_login_and_bounded_policy_query_count(self):
        item = self.publish(self.draft())
        self.assertFalse(self.access(item).allowed)
        apply_period(self.period())
        with CaptureQueriesContext(connection) as queries:
            self.assertTrue(self.access(item).allowed)
        self.assertLessEqual(len(queries), 10)

    def test_multi_show_bundle_and_revoked_live_offer(self):
        group = networks.create_network(self.owner, self.tenant, "Coverage", key=uuid4())
        second = self.published_show_with_slug("second")
        first_item = self.publish(self.draft("one"))
        second_item = self.publish(
            self.episode(
                second,
                "two",
                visibility=Visibility.MEMBERS,
                public_available_at=None,
                premium_available_at=self.start,
            )
        )
        for show in (self.channel, second):
            networks.associate(self.owner, self.tenant, group.pk, show.id, 1, include=True)
        family = self.offer("channels", Action.STREAM, Action.CLIP, Action.LIVE, network=group.pk)
        self.subscribe(family)
        for item in (first_item, second_item):
            target = Resource(self.tenant, item.show_id, item.pk)
            self.assertTrue(AccessPolicy.evaluate(self.listener, target, Action.CLIP).allowed)
            self.assertTrue(AccessPolicy.evaluate(self.listener, target, Action.STREAM).allowed)
            self.assertFalse(AccessPolicy.evaluate(self.listener, target, Action.RSS).allowed)
        for action in (Action.PARTICIPATE, Action.SPONSOR):
            gate = self.permit(first_item, action)
            self.assertFalse(self.access(first_item, action, gate=gate).allowed)
            row = memberships.grant(self.admin, self.award(first_item, action), key=uuid4())
            self.assertTrue(self.access(first_item, action, gate=gate).allowed)
            memberships.revoke(self.admin, self.channel.id, row.id, "withdrawn", key=uuid4())
            self.assertEqual(self.access(first_item, action, gate=gate).reason, "revoked")
            self.assertTrue(
                self.access(
                    first_item, Action.LIVE, gate=self.permit(first_item, Action.LIVE)
                ).allowed
            )

    def published_show_with_slug(self, slug):
        show = self.show(slug)
        review = self.approve(show, self.upload(show, ART))
        return editorial.publish(self.publisher, self.tenant, Target.of(show), review.pk)

    def test_schedule_publishes_once_and_admits_matching_member_only(self):
        item = self.draft(policy=Visibility.PLAN)
        self.bind(item, self.fan)
        when = self.now + timedelta(minutes=1)
        scheduled = self.publish(item, when=when)
        with patch("django.utils.timezone.now", return_value=when):
            self.assertEqual(run(), (1, 0))
            self.assertEqual(run(), (0, 0))
            self.assertFalse(self.access(scheduled).allowed)
            apply_period(self.period())
            self.assertTrue(self.access(scheduled).allowed)
