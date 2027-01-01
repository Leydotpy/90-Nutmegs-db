from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import serializers

from api.v1 import creators as api
from config.publish_catalogue import run
from domains.content.commands import (
    Conflict,
    EpisodeDraft,
    Mandate,
    Schedule,
    SeasonDraft,
    ShowDraft,
)
from domains.content.models import Ownership, PublicationIntent, Show, State, Visibility
from domains.content.selectors import Feed, detail
from domains.content.services import Target, create_platform, release
from domains.creators import editorial, networks, selectors, teams
from domains.creators.authority import (
    Access,
    Capability,
    StepUpRequired,
    Studio,
    operation,
    permission,
)
from domains.creators.models import (
    CreatorAudit,
    CreatorProfile,
    Decision,
    Invitation,
    Membership,
    NetworkShow,
    Review,
    Role,
    Stewardship,
    Transfer,
)
from domains.identity.models import User
from domains.media.intents import reserve
from domains.media.lifecycle import withdraw
from domains.media.services import finalise, issue
from tests.identity_fixtures import account
from tests.test_media import ART, AUDIO, MediaFixture, TestStorage
from tests.test_public_accounts import parallel


class CreatorFixture(TransactionTestCase):
    def setUp(self):
        self.proofs = {}
        self.owner = self.actor()
        self.org = teams.create_organization(self.owner, "Home", key=uuid4())
        self.tenant = self.org.pk
        self.other = self.actor()
        self.away = teams.create_organization(self.other, "Away", key=uuid4())
        self.store = TestStorage()

    def actor(self):
        user = account()
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        identifier = uuid4()
        self.proofs[identifier] = Access(
            user.pk,
            identifier,
            settings.AUTH_ISSUER,
            "90nutmegs-studio",
            "https://api.example.test/studio/",
            frozenset(Capability),
            timezone.now() + timedelta(minutes=5),
            "webauthn",
            timezone.now(),
        )
        actor = Studio(user.pk, identifier, "https://api.example.test/studio/", self.proofs.get)
        teams.profile(actor, "Creator")
        return actor

    def member(self, role=Role.EDITOR):
        actor = self.actor()
        invitation = teams.invite(self.owner, self.tenant, actor.subject, role, key=uuid4())
        return actor, teams.accept(actor, self.tenant, invitation.pk)

    def show(self, slug="matchday"):
        draft = ShowDraft(slug, "Matchday", "en", description="Match coverage")
        return editorial.create(self.owner, self.tenant, draft, key=uuid4())

    def episode(self, show, slug="preview", **changes):
        draft = EpisodeDraft(
            show.pk,
            slug,
            "Preview",
            Visibility.PUBLIC,
            description="Round one",
            duration_ms=1250,
            public_available_at=timezone.now(),
        )
        return editorial.create(self.owner, self.tenant, replace(draft, **changes), key=uuid4())

    def reserve(self, spec):
        return reserve(self.editor, self.target, spec, key=uuid4(), store=self.store)

    def issue(self, intent):
        return issue(self.editor, self.target, intent.pk, self.store)

    def upload(self, item, spec=AUDIO):
        self.editor = editorial.media_editor(self.owner, self.tenant, Target.of(item).show_id)
        self.target = Target.of(item)
        self.store.resource = "asset-" + str(uuid4())
        intent = MediaFixture.issued(self, spec)
        return finalise(self.editor, self.target, intent.pk, self.store)

    def submit(self, item, asset):
        return editorial.submit(
            self.owner,
            self.tenant,
            Target.of(item),
            asset_version=asset.pk if asset else None,
            key=uuid4(),
        )

    def approve(self, item, asset):
        review = self.submit(item, asset)
        return editorial.decide(
            self.publisher,
            self.tenant,
            Target.of(item),
            review.pk,
            1,
            Decision.APPROVED,
            rights_ticket=uuid4(),
        )

    def published_show(self):
        show = self.show()
        review = self.approve(show, self.upload(show, ART))
        return editorial.publish(self.publisher, self.tenant, Target.of(show), review.pk)


class TeamTests(CreatorFixture):
    def test_profile_and_organization_retries_never_create_identity_or_staff_rights(self):
        profile = teams.profile(self.owner, "New", version=1)
        self.assertEqual(profile.version, 2)
        with self.assertRaisesRegex(Conflict, "stale_version"):
            teams.profile(self.owner, "Edit", version=1)
        key = uuid4()
        org = teams.create_organization(self.owner, "Name", key=key)
        self.assertEqual(org, teams.create_organization(self.owner, "Name", key=key))
        with self.assertRaisesRegex(Conflict, "idempotency_conflict"):
            teams.create_organization(self.owner, "Other", key=key)
        self.assertEqual(User.objects.count(), CreatorProfile.objects.count())
        self.assertFalse(User.objects.filter(is_staff=True).exists())
        self.assertFalse(User.user_permissions.through.objects.exists())

    def test_only_live_studio_access_and_fresh_step_up(self):
        grant = self.proofs[self.owner.grant_id]
        for fields in (
            {"client": "90nutmegs-admin"},
            {"client": "90nutmegs-web"},
            {"resource": "other"},
            {"issuer": "other"},
            {"subject": self.other.subject},
            {"grant_id": uuid4()},
            {"scopes": frozenset({"staff.action"})},
            {"expires_at": timezone.now()},
        ):
            self.proofs[grant.grant_id] = replace(grant, **fields)
            with self.assertRaises(PermissionDenied):
                selectors.shows(self.owner, self.tenant)
        for fields in (
            {"method": "recovery_codes"},
            {"proved_at": timezone.now() - timedelta(minutes=5)},
            {"proved_at": timezone.now() + timedelta(minutes=1)},
        ):
            self.proofs[grant.grant_id] = replace(grant, **fields)
            with self.assertRaises(StepUpRequired):
                teams.create_organization(self.owner, "Denied", key=uuid4())
        del self.proofs[grant.grant_id]
        with self.assertRaises(PermissionDenied):
            selectors.shows(self.owner, self.tenant)

    def test_invitation_expiry_revocation_replay_and_recipient(self):
        key = uuid4()
        data = {"recipient": str(self.other.subject), "role": "editor"}
        first = api.invite(self.owner, self.tenant, data, key=key)
        self.assertEqual(first, api.invite(self.owner, self.tenant, data, key=key))
        with self.assertRaises(PermissionDenied):
            api.accept(self.actor(), self.tenant, first["id"])
        with self.assertRaises(PermissionDenied):
            api.accept(self.other, self.away.pk, first["id"])
        teams.revoke_invite(self.owner, self.tenant, first["id"])
        with self.assertRaises(Conflict):
            api.accept(self.other, self.tenant, first["id"])
        second = api.invite(self.owner, self.tenant, data, key=uuid4())
        with patch("domains.creators.teams.timezone.now", return_value=second["expires_at"]):
            with self.assertRaisesRegex(Conflict, "invitation_unavailable"):
                api.accept(self.other, self.tenant, second["id"])
        api.accept(self.other, self.tenant, second["id"])
        with self.assertRaises(Conflict):
            api.accept(self.other, self.tenant, second["id"])
        self.assertEqual(Membership.objects.count(), 1)
        self.assertEqual(Invitation.objects.filter(accepted_at__isnull=False).count(), 1)

    def test_concurrent_acceptance_has_one_effect(self):
        invitation = teams.invite(
            self.owner, self.tenant, self.other.subject, Role.EDITOR, key=uuid4()
        )

        def redeem():
            try:
                teams.accept(self.other, self.tenant, invitation.pk)
                return True
            except Conflict:
                return False

        self.assertCountEqual(parallel(redeem, redeem), [True, False])
        self.assertEqual(CreatorAudit.objects.filter(action="team.join").count(), 1)

    def test_matrix_and_administration_cannot_escalate(self):
        matrix = {
            Role.ADMIN: {"read", "edit", "media", "team", "network"},
            Role.EDITOR: {"read", "edit", "media"},
            Role.PUBLISHER: {"read", "publish"},
            Role.PRODUCER: {"read", "media"},
            Role.VIEWER: {"read"},
        }
        for role, actions in matrix.items():
            actor, member = self.member(role)
            for capability in Capability:
                with operation():
                    if capability.value.split(".")[1] in actions:
                        self.assertEqual(
                            permission(self.org, actor.subject, capability).appointment_id,
                            member.pk,
                        )
                    else:
                        with self.assertRaises(PermissionDenied):
                            permission(self.org, actor.subject, capability)
        admin, membership = self.member(Role.ADMIN)
        for role in (Role.ADMIN, Role.PUBLISHER, "owner", "staff"):
            with self.assertRaises(PermissionDenied):
                teams.invite(admin, self.tenant, self.other.subject, role, key=uuid4())
        with self.assertRaises(PermissionDenied):
            teams.change_member(admin, self.tenant, membership.pk, 1, role=Role.PUBLISHER)

    def test_removal_invalidates_prior_invitation_and_session(self):
        admin, member = self.member(Role.ADMIN)
        invitation = teams.invite(admin, self.tenant, self.other.subject, Role.EDITOR, key=uuid4())
        teams.change_member(self.owner, self.tenant, member.id, 1, role=None)
        with self.assertRaises(PermissionDenied):
            teams.accept(self.other, self.tenant, invitation.pk)
        with self.assertRaises(PermissionDenied):
            selectors.shows(admin, self.tenant)
        with self.assertRaises(PermissionDenied):
            self.show_as(admin)

    def show_as(self, actor):
        return editorial.create(actor, self.tenant, ShowDraft("x", "Title", "en"), key=uuid4())

    def test_mass_assignment_and_cross_tenant_access_are_denied(self):
        for name in ("is_staff", "tenant", "subject", "capabilities", "owner"):
            with self.assertRaises(serializers.ValidationError):
                api.invite(
                    self.owner,
                    self.tenant,
                    {"recipient": self.other.subject, "role": "viewer", name: True},
                    key=uuid4(),
                )
        with self.assertRaises(PermissionDenied):
            self.show_as(self.other)
        with self.assertRaises(PermissionDenied):
            selectors.shows(self.other, self.tenant)
        self.assertFalse(Invitation.objects.exists())


class PublishingTests(CreatorFixture):
    def setUp(self):
        super().setUp()
        self.publisher, self.membership = self.member(Role.PUBLISHER)

    def test_publish_show_season_and_episode_through_existing_catalogue(self):
        show = self.published_show()
        self.assertEqual(show.ownership, Ownership.ORGANIZATION)
        season = editorial.create(
            self.owner,
            self.tenant,
            SeasonDraft(show.pk, "season", "Season", 1, description="First"),
            key=uuid4(),
        )
        review = self.approve(season, None)
        editorial.publish(self.publisher, self.tenant, Target.of(season), review.pk)
        episode = self.episode(show, season_id=season.pk)
        output = self.upload(episode)
        target = Target.of(episode)
        card = api.episode(self.owner, self.tenant, show.pk, episode.pk)
        row = api.submit(
            self.owner, self.tenant, target, output.pk, key=uuid4(), if_match=card["etag"]
        )
        api.decide(
            self.publisher,
            self.tenant,
            target,
            row["id"],
            {"decision": "approved", "rights_ticket": uuid4()},
            if_match=row["etag"],
        )
        launched = api.publish(
            self.publisher, self.tenant, target, {"review": row["id"]}, if_match=card["etag"]
        )
        self.assertEqual(launched["status"], State.PUBLISHED)
        self.assertEqual(detail(Feed("episode", show.pk), episode.pk).pk, episode.pk)
        self.assertEqual(PublicationIntent.objects.count(), 3)
        self.assertNotIn("resource", card)
        self.assertEqual(Review.objects.filter(decision=Decision.APPROVED).count(), 3)

    def test_organization_never_inherits_platform_editor(self):
        show = self.show()
        with self.assertRaises(PermissionDenied):
            release(lambda: Mandate(uuid4(), uuid4(), 1), Target.of(show), rights_ticket=uuid4())
        with self.assertRaises(PermissionDenied):
            create_platform(
                editorial.media_editor(self.owner, self.tenant, show.pk),
                ShowDraft("platform", "Platform", "en"),
                key=uuid4(),
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Show.objects.filter(pk=show.pk).update(
                status=State.PUBLISHED, published_at=timezone.now(), version=2
            )

    def test_scheduled_actor_revocation_and_cancellation(self):
        show = self.show()
        review = self.approve(show, self.upload(show, ART))
        when = timezone.now() + timedelta(minutes=1)
        scheduled = editorial.publish(
            self.publisher, self.tenant, Target.of(show), review.id, schedule=Schedule(when, "UTC")
        )
        teams.change_member(self.owner, self.tenant, self.membership.id, 1, role=None)
        with patch("django.utils.timezone.now", return_value=when):
            self.assertEqual(run(), (0, 1))
        draft = editorial.cancel(self.owner, self.tenant, Target.of(scheduled))
        self.assertEqual(draft.status, State.DRAFT)

    def test_missing_metadata_and_withdrawn_media(self):
        show = self.show()
        with self.assertRaises(Conflict):
            self.submit(show, None)
        artwork = self.upload(show, ART)
        row = self.approve(show, artwork)
        withdraw(self.editor, self.target, artwork.pk)
        with self.assertRaisesRegex(Conflict, "asset_not_ready"):
            editorial.publish(self.publisher, self.tenant, Target.of(show), row.id)
        with self.assertRaises(ValidationError):
            editorial.create(self.owner, self.tenant, ShowDraft("invalid", "", "en"), key=uuid4())


class TransferTests(CreatorFixture):
    def test_network_and_transfer(self):
        show = self.show()
        network = networks.create_network(self.owner, self.tenant, "Football", key=uuid4())
        networks.associate(self.owner, self.tenant, network.id, show.id, 1, include=True)
        tag = api.shows(self.owner, self.tenant, network=network.id)["results"][0][
            "stewardship_etag"
        ]
        proposal = api.transfer(
            self.owner, self.tenant, show.id, self.away.pk, if_match=tag, key=uuid4()
        )
        accepted = api.accept_transfer(
            self.other, self.away.pk, proposal["id"], show.id, if_match=tag
        )
        self.assertEqual(accepted["stewardship_etag"], api.stewardship_etag(show.id, 2))
        self.assertFalse(NetworkShow.objects.exists())
        self.assertEqual(api.shows(self.owner, self.tenant)["results"], [])
        self.assertEqual(len(api.shows(self.other, self.away.pk)["results"]), 1)
        change = CreatorAudit.objects.get(action="show.transfer")
        self.assertEqual(
            (change.previous_organization_id, change.organization_id), (self.tenant, self.away.pk)
        )
        self.assertIsNotNone(Transfer.objects.get().accepted_at)

    def test_bounded_cursor_and_tenant(self):
        for n in range(4):
            self.show(f"match-{n}")
        with CaptureQueriesContext(connection) as captured:
            first = selectors.shows(self.owner, self.tenant, limit=2)
        second = selectors.shows(self.owner, self.tenant, limit=2, after=first.after)
        self.assertEqual(len({row.id for row in first.results + second.results}), 4)
        self.assertLessEqual(len(captured), 6)
        with self.assertRaises(ValueError):
            selectors.shows(self.owner, self.tenant, limit=51)
        self.assertEqual(Stewardship.objects.count(), 4)


class SchemaTests(TransactionTestCase):
    def test_empty_rollback_and_populated_refusal(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("creators", None)])
        self.assertNotIn("creators_creatorprofile", connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        CreatorProfile.objects.create(user=account(), name="Keeper")
        with self.assertRaisesRegex(DatabaseError, "Preserve populated creator"):
            MigrationExecutor(connection).migrate([("creators", None)])
        self.assertEqual(CreatorProfile.objects.count(), 1)


class GuardTests(CreatorFixture):
    def setUp(self):
        super().setUp()
        self.publisher, self.membership = self.member(Role.PUBLISHER)

    def test_missing_rights_self_review_and_explicit_rejection(self):
        show = self.show()
        target = Target.of(show)
        art = self.upload(show, ART)
        row = self.submit(show, art)
        with self.assertRaises(Conflict):
            editorial.decide(self.publisher, self.tenant, target, row.pk, 1, Decision.APPROVED)
        with self.assertRaises(PermissionDenied):
            editorial.decide(
                self.owner, self.tenant, target, row.pk, 1, Decision.APPROVED, rights_ticket=uuid4()
            )
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.publisher, self.tenant, target, row.pk)
        editorial.decide(self.publisher, self.tenant, target, row.pk, 1, Decision.REJECTED)
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.publisher, self.tenant, target, row.pk)
        approved = self.approve(show, art)
        editorial.decide(self.publisher, self.tenant, target, approved.id, 2, Decision.REVOKED)
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.publisher, self.tenant, target, approved.id)

    def test_edited_draft_invalidates_approval_and_http_preconditions(self):
        show = self.show()
        target = Target.of(show)
        review = self.approve(show, self.upload(show, ART))
        for header, reason in (
            (None, "precondition_required"),
            ("*", "stale_version"),
            (api.etag(uuid4(), 1), "stale_version"),
        ):
            with self.assertRaisesRegex(Conflict, reason):
                api.publish(
                    self.publisher, self.tenant, target, {"review": review.id}, if_match=header
                )
        fresh = editorial.edit(
            self.owner,
            self.tenant,
            target,
            ShowDraft(show.slug, "Changed", "en", description="A different description"),
        )
        with self.assertRaisesRegex(Conflict, "stale_version"):
            editorial.publish(self.publisher, self.tenant, target, review.pk)
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.publisher, self.tenant, Target.of(fresh), review.pk)
        self.assertFalse(PublicationIntent.objects.exists())

    def test_no_cross_show_or_cross_tenant_draft_or_asset_claim(self):
        show = self.show()
        other = self.show("other")
        artwork = self.upload(show, ART)
        with self.assertRaisesRegex(Conflict, "asset_not_ready"):
            self.submit(other, artwork)
        with self.assertRaises(PermissionDenied):
            editorial.submit(
                self.other, self.away.pk, Target.of(show), asset_version=artwork.pk, key=uuid4()
            )
        episode = self.episode(show)
        with self.assertRaises(PermissionDenied):
            api.episode(self.owner, self.tenant, other.pk, episode.pk)
        with self.assertRaises(PermissionDenied):
            api.episode(self.other, self.away.pk, show.pk, episode.pk)
        media = editorial.media_editor(self.owner, self.tenant, show.pk)
        with self.assertRaises(PermissionDenied):
            reserve(media, Target.of(other), ART, key=uuid4(), store=self.store)

    def test_producer_cannot_review_publish_edit_or_claim_staff_media(self):
        show = self.show()
        producer, _ = self.member(Role.PRODUCER)
        art = self.upload(show, ART)
        review = self.approve(show, art)
        with self.assertRaises(PermissionDenied):
            editorial.publish(producer, self.tenant, Target.of(show), review.id)
        with self.assertRaises(PermissionDenied):
            editorial.submit(
                producer, self.tenant, Target.of(show), asset_version=art.id, key=uuid4()
            )
        with self.assertRaises(PermissionDenied):
            editorial.create(producer, self.tenant, ShowDraft("h", "Host", "en"), key=uuid4())
        with self.assertRaises(PermissionDenied):
            release(
                editorial.media_editor(producer, self.tenant, show.id),
                Target.of(show),
                rights_ticket=uuid4(),
            )

    def test_episode_metadata_duration_commercial_and_parent_gates(self):
        show = self.show()
        for slug, changes, error in (
            ("no-description", {"description": ""}, "incomplete_metadata"),
            ("duration", {"duration_ms": 50}, "master_mismatch"),
            (
                "members",
                {"visibility": Visibility.MEMBERS, "public_available_at": None},
                "commercial_policy_unavailable",
            ),
        ):
            item = self.episode(show, slug, **changes)
            media = self.upload(item)
            with self.assertRaisesRegex(Conflict, error):
                self.submit(item, media)
        item = self.episode(show)
        review = self.approve(item, self.upload(item))
        with self.assertRaisesRegex(Conflict, "parent_unpublished"):
            editorial.publish(self.publisher, self.tenant, Target.of(item), review.pk)

    def test_successful_scheduler_rechecks_and_emits_once(self):
        show = self.show()
        row = self.approve(show, self.upload(show, ART))
        when = timezone.now() + timedelta(hours=2)
        payload = {"review": row.pk, "when": when.isoformat(), "zone": "UTC"}
        api.publish(
            self.publisher, self.tenant, Target.of(show), payload, if_match=api.etag(show.pk, 1)
        )
        self.assertEqual(run(), (0, 0))
        with patch("django.utils.timezone.now", return_value=when):
            self.assertEqual(run(), (1, 0))
            self.assertEqual(run(), (0, 0))
        self.assertEqual(CreatorAudit.objects.filter(action="draft.release_due").count(), 1)
        self.assertEqual(PublicationIntent.objects.count(), 1)

    def test_schedule_is_held_when_media_withdrawn(self):
        show = self.show()
        art = self.upload(show, ART)
        row = self.approve(show, art)
        when = timezone.now() + timedelta(hours=1)
        scheduled = editorial.publish(
            self.publisher, self.tenant, Target.of(show), row.pk, schedule=Schedule(when, "UTC")
        )
        withdraw(self.editor, Target.of(scheduled), art.pk)
        with patch("django.utils.timezone.now", return_value=when):
            self.assertEqual(run(), (0, 1))
        self.assertFalse(PublicationIntent.objects.exists())

    def test_unverified_and_removed_accounts_cannot_publish(self):
        show = self.show()
        row = self.approve(show, self.upload(show, ART))
        EmailAddress.objects.filter(user_id=self.publisher.subject).update(verified=False)
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.publisher, self.tenant, Target.of(show), row.pk)

    def test_concurrent_release_commits_one_visibility_change(self):
        show = self.show()
        row = self.approve(show, self.upload(show, ART))

        def publish():
            try:
                editorial.publish(self.publisher, self.tenant, Target.of(show), row.pk)
                return True
            except Conflict:
                return False

        self.assertCountEqual(parallel(publish, publish), [True, False])
        self.assertEqual(PublicationIntent.objects.count(), 1)

    def test_transfer_invalidates_old_approval_and_studio_media_rights(self):
        show = self.show()
        art = self.upload(show, ART)
        review = self.approve(show, art)
        request = networks.propose(self.owner, self.tenant, show.id, 1, self.away.pk, key=uuid4())
        networks.accept_transfer(self.other, self.away.pk, request.pk, show.id, 1)
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.publisher, self.tenant, Target.of(show), review.id)
        with self.assertRaises(PermissionDenied):
            editorial.publish(self.other, self.away.pk, Target.of(show), review.id)
        with self.assertRaises(PermissionDenied):
            withdraw(self.editor, Target.of(show), art.pk)
        next_review = editorial.submit(
            self.other, self.away.pk, Target.of(show), asset_version=art.pk, key=uuid4()
        )
        self.assertEqual(next_review.stewardship_version, 2)

    def test_cannot_reassign_by_update_or_delete_and_rollback_on_audit_error(self):
        show = self.show()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stewardship.objects.filter(pk=show.id).update(organization=self.away, version=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stewardship.objects.filter(pk=show.id).delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            CreatorAudit.objects.all().update(action="forged")
        transfer = networks.propose(self.owner, self.tenant, show.id, 1, self.away.pk, key=uuid4())
        with patch("domains.creators.networks.log", side_effect=RuntimeError("rollback")):
            with self.assertRaises(RuntimeError):
                networks.accept_transfer(self.other, self.away.pk, transfer.pk, show.pk, 1)
        transfer.refresh_from_db()
        self.assertIsNone(transfer.accepted_at)
        self.assertEqual(Stewardship.objects.get().organization, self.org)

    def test_ownership_transfer_is_two_party_fresh_expiring_and_revocable(self):
        show = self.show()
        for actor in (self.publisher, self.other):
            with self.assertRaises(PermissionDenied):
                networks.propose(actor, self.tenant, show.id, 1, self.away.pk, key=uuid4())
        transfer = networks.propose(self.owner, self.tenant, show.id, 1, self.away.pk, key=uuid4())
        with self.assertRaises(PermissionDenied):
            networks.accept_transfer(self.owner, self.away.pk, transfer.pk, show.pk, 1)
        with patch("django.utils.timezone.now", return_value=transfer.expires_at):
            with self.assertRaises((PermissionDenied, Conflict)):
                networks.accept_transfer(self.other, self.away.pk, transfer.pk, show.pk, 1)
        networks.rescind(self.owner, self.tenant, show.pk, transfer.pk)
        with self.assertRaises(Conflict):
            networks.accept_transfer(self.other, self.away.pk, transfer.pk, show.pk, 1)

    def test_network_membership_cannot_bridge_tenants_or_survive_transfer(self):
        show = self.show()
        theirs = networks.create_network(self.other, self.away.pk, "Away", key=uuid4())
        with self.assertRaises(PermissionDenied):
            networks.associate(self.owner, self.tenant, theirs.pk, show.pk, 1, include=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            NetworkShow.objects.create(network=theirs, stewardship_id=show.id)
        with self.assertRaises(PermissionDenied):
            selectors.shows(self.owner, self.tenant, network=theirs.pk)
        self.assertFalse(NetworkShow.objects.exists())

    def test_pending_ingress_blocks_transfer(self):
        show = self.show()
        editor = editorial.media_editor(self.owner, self.tenant, show.pk)
        reserve(editor, Target.of(show), ART, key=uuid4(), store=self.store)
        with self.assertRaisesRegex(Conflict, "resolve_pending_work"):
            networks.propose(self.owner, self.tenant, show.pk, 1, self.away.pk, key=uuid4())


class AccessBoundaryTests(CreatorFixture):
    def test_pending_offers_only_reach_the_named_recipient(self):
        invited = self.actor()
        receipt = teams.invite(self.owner, self.tenant, invited.subject, Role.VIEWER, key=uuid4())
        self.assertEqual(api.invitations(self.other), [])
        page = api.invitations(invited)
        self.assertEqual(page[0]["id"], receipt.pk)
        self.assertEqual(set(page[0]), {"id", "name", "organization", "role", "expires_at"})
        with self.assertRaises(PermissionDenied):
            api.shows(invited, self.tenant)
        teams.accept(invited, self.tenant, receipt.pk)
        self.assertEqual(api.invitations(invited), [])
        show = self.show()
        proposal = networks.propose(self.owner, self.tenant, show.id, 1, self.away.pk, key=uuid4())
        self.assertEqual(api.transfers(self.other, self.away.pk)[0]["id"], proposal.id)
        with self.assertRaises(PermissionDenied):
            api.transfers(invited, self.away.pk)
        networks.accept_transfer(self.other, self.away.pk, proposal.pk, show.pk, 1)
        self.assertEqual(api.transfers(self.other, self.away.pk), [])

    def test_staff_scope_denial_logs_no_actor_tenant_or_session(self):
        from config.telemetry import SafeFormatter

        proof = self.proofs[self.owner.grant_id]
        self.proofs[proof.grant_id] = replace(proof, scopes=frozenset({"staff.action"}))
        with self.assertLogs("domains.creators.authority", level="WARNING") as captured:
            with self.assertRaises(PermissionDenied):
                selectors.shows(self.owner, self.tenant)
        message = SafeFormatter().format(captured.records[0])
        self.assertIn("studio_denied", message)
        self.assertNotIn(str(self.owner.subject), message)
        self.assertNotIn(str(self.owner.grant_id), message)
        self.assertNotIn(str(self.tenant), message)

    def test_creator_actor_revoked_mid_upload_cannot_bind_a_grant(self):
        actor, member = self.member(Role.PRODUCER)
        show = self.show()
        editor = editorial.media_editor(actor, self.tenant, show.id)
        target = Target.of(show)
        intent = reserve(editor, target, ART, key=uuid4(), store=self.store)
        original = self.store.issue

        def revoke_during_issue(request, *, timeout):
            teams.change_member(self.owner, self.tenant, member.pk, 1, role=None)
            return original(request, timeout=timeout)

        with patch.object(self.store, "issue", side_effect=revoke_during_issue):
            with self.assertRaises(PermissionDenied):
                issue(editor, target, intent.pk, self.store)
        intent.version.refresh_from_db()
        self.assertEqual(intent.version.state, "unknown")

    def test_v1_team_network_and_draft_versions(self):
        updated = api.save_profile(self.owner, "Host", if_match=api.etag(self.owner.subject, 1))
        self.assertEqual(updated["name"], "Host")
        tenant = api.organization(self.owner, "League", key=uuid4())["id"]
        brand = api.network(self.owner, tenant, "Channel", description="League", key=uuid4())
        draft = ShowDraft("weekend", "Weekend", "en")
        show = api.create(self.owner, tenant, draft, key=uuid4())
        target = Target(show["id"], "show", show["id"], 1)
        edited = api.edit(
            self.owner, tenant, target, replace(draft, title="Updated"), if_match=show["etag"]
        )
        self.assertEqual(edited["etag"], api.etag(show["id"], 2))
        with self.assertRaises(Conflict):
            api.associate(
                self.owner, tenant, brand["id"], show["id"], include=True, if_match=show["etag"]
            )
        tag = api.shows(self.owner, tenant)["results"][0]["stewardship_etag"]
        api.associate(self.owner, tenant, brand["id"], show["id"], include=True, if_match=tag)
        page = api.shows(self.owner, tenant, network=brand["id"])
        self.assertEqual(page["results"][0]["title"], "Updated")
        viewer, row = self.member(Role.VIEWER)
        result = api.change_member(
            self.owner, self.tenant, row.id, role=Role.EDITOR, if_match=api.etag(row.id, 1)
        )
        self.assertEqual(result["role"], "editor")
        with self.assertRaisesRegex(Conflict, "stale_version"):
            api.change_member(
                self.owner, self.tenant, row.id, role=None, if_match=api.etag(row.id, 1)
            )
        with self.assertRaises(PermissionDenied):
            api.shows(viewer, tenant)

    def test_concurrent_transfer_replay_cannot_leave_two_stewards(self):
        show = self.show()
        offered = networks.propose(self.owner, self.tenant, show.pk, 1, self.away.pk, key=uuid4())

        def accept():
            try:
                networks.accept_transfer(self.other, self.away.pk, offered.id, show.pk, 1)
                return True
            except (PermissionDenied, Conflict):
                return False

        self.assertCountEqual(parallel(accept, accept), [True, False])
        self.assertEqual(Stewardship.objects.get(pk=show.pk).organization, self.away)
        self.assertEqual(CreatorAudit.objects.filter(action="show.transfer").count(), 1)
