from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import F
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from api.v1.catalogue import collection, document
from domains.content.commands import (
    Conflict,
    EpisodeDraft,
    Mandate,
    Schedule,
    SeasonDraft,
    ShowDraft,
)
from domains.content.models import (
    EditorialTopic,
    Episode,
    Ownership,
    PublicationAudit,
    PublicationIntent,
    PublicationRevision,
    Show,
    State,
    Visibility,
)
from domains.content.selectors import Feed, InvalidPage, detail, page, window
from domains.content.services import (
    Target,
    archive,
    cancel,
    create_platform,
    due,
    release,
    release_due,
    replace_draft,
    restore,
)
from tests.test_public_accounts import parallel


def deny(*args):
    raise PermissionDenied


class CatalogueFixture:
    def setUp(self):
        super().setUp()
        self.grant = Mandate(uuid4(), uuid4(), 1)
        self.viewer = uuid4()
        self.show = self.make(ShowDraft("news", "News", "en"))
        self.shows = Feed("show")
        self.episodes = Feed("episode", self.show.pk)

    def editor(self):
        return self.grant

    def recheck(self, approval):
        if approval != self.grant:
            raise PermissionDenied

    def make(self, draft):
        return create_platform(self.editor, draft, key=uuid4())

    def publish(self, item):
        return release(self.editor, Target.of(item), rights_ticket=uuid4())

    def draft(self, slug="cup", **fields):
        base = EpisodeDraft(
            self.show.pk, slug, "Cup preview", Visibility.PUBLIC, public_available_at=timezone.now()
        )
        return replace(base, **fields)

    def schedule(self, item, instant):
        return release(
            self.editor,
            Target.of(item),
            rights_ticket=uuid4(),
            schedule=Schedule(instant, "UTC"),
        )


class CatalogueTests(CatalogueFixture, TestCase):
    def test_retry_reauthorizes_and_conflicting_payload_cannot_create_twice(self):
        draft = self.draft()
        key = uuid4()
        first = create_platform(self.editor, draft, key=key)
        self.assertEqual(create_platform(self.editor, draft, key=key), first)
        self.assertEqual(PublicationRevision.objects.filter(object_id=first.pk).count(), 1)
        with self.assertRaisesRegex(Conflict, "idempotency_conflict"):
            create_platform(self.editor, replace(draft, title="New"), key=key)
        with self.assertRaises(PermissionDenied):
            create_platform(deny, draft, key=key)
        with self.assertRaisesRegex(Conflict, "catalogue_conflict"):
            self.make(draft)
        self.assertEqual(Episode.objects.count(), 1)

    def test_only_explicit_platform_scope_and_live_authority(self):
        for scope in (Ownership.UNASSIGNED, Ownership.ORGANIZATION):
            show = Show.objects.create(ownership=scope, title="Hidden", slug=scope, language="en")
            with self.assertRaises(PermissionDenied):
                self.publish(show)
            with self.assertRaises(PermissionDenied):
                self.make(self.draft(show_id=show.pk))
            self.assertIsNone(detail(self.shows, show.slug))
        with self.assertRaises(PermissionDenied):
            release(deny, Target.of(self.show), rights_ticket=uuid4())
        with self.assertRaises(ValidationError):
            release(self.editor, Target.of(self.show), rights_ticket=None)
        self.assertFalse(PublicationIntent.objects.exists())

    def test_draft_edit_stale_parent_and_immutable_url(self):
        first = self.make(self.draft())
        target = Target.of(first)
        with self.assertRaisesRegex(Conflict, "parent_unpublished"):
            self.publish(first)
        with self.assertRaises(PermissionDenied):
            replace_draft(self.editor, target, self.draft("rename"))
        revised = replace_draft(self.editor, target, self.draft(title="Edited"))
        self.assertEqual((revised.title, revised.version), ("Edited", 2))
        with self.assertRaisesRegex(Conflict, "stale_version"):
            release(self.editor, target, rights_ticket=uuid4())
        self.publish(self.show)
        live = self.publish(revised)
        with self.assertRaisesRegex(Conflict, "invalid_transition"):
            self.publish(live)
        with self.assertRaisesRegex(Conflict, "invalid_transition"):
            replace_draft(self.editor, Target.of(live), self.draft())

    def test_cross_show_season_is_impossible_for_commands_and_bulk_writes(self):
        other = self.make(ShowDraft("second", "Second", "en"))
        season = self.make(SeasonDraft(other.pk, "fall", "Fall", 1))
        with self.assertRaises(PermissionDenied):
            self.make(self.draft(season_id=season.pk))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Episode.objects.bulk_create(
                [
                    Episode(
                        title="Bad",
                        slug="bad",
                        show=self.show,
                        season=season,
                        visibility=Visibility.PUBLIC,
                    )
                ]
            )
        item = self.make(self.draft())
        with self.assertRaises(PermissionDenied):
            replace_draft(self.editor, Target.of(item), self.draft(show_id=other.pk))
        with self.assertRaises(PermissionDenied):
            release(self.editor, replace(Target.of(item), show_id=other.pk), rights_ticket=uuid4())

    def test_database_guards_against_reparenting_rogue_states_and_audit_edits(self):
        other = self.make(ShowDraft("another", "Another", "en"))
        item = self.make(self.draft())
        for change in (
            {"show": other},
            {"slug": "changed"},
            {"status": State.ARCHIVED},
            {"status": State.PUBLISHED},
            {"preview_ms": 21, "duration_ms": 20},
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Episode.objects.filter(pk=item.pk).update(version=F("version") + 1, **change)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PublicationAudit.objects.update(action="rewrite")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Show.objects.filter(pk=other.pk).delete()

    def test_season_slugs_and_positive_ordinals_are_scoped_to_the_show(self):
        other = self.make(ShowDraft("other", "Other", "en"))
        first = SeasonDraft(self.show.pk, "spring", "Spring", 1, number=1)
        self.make(first)
        self.make(replace(first, show_id=other.pk))
        with self.assertRaises(ValidationError):
            self.make(replace(first, position=2, number=2))
        with self.assertRaises(ValidationError):
            self.make(replace(first, slug="fall", position=0, number=2))

    def test_season_visibility_archive_and_explicit_restore(self):
        show = self.publish(self.show)
        season = self.make(SeasonDraft(show.pk, "first", "First", 1, number=1))
        episode = self.make(self.draft(season_id=season.pk))
        with self.assertRaisesRegex(Conflict, "parent_unpublished"):
            self.publish(episode)
        season = self.publish(season)
        episode = self.publish(episode)
        self.assertEqual(detail(self.episodes, episode.slug), episode)
        self.assertEqual(detail(self.episodes, episode.pk), episode)
        self.assertEqual(detail(Feed("season", show.pk), season.pk), season)
        self.assertIsNone(detail(Feed("episode", show.pk, uuid4()), episode.pk))
        for parent in (show, season):
            with self.assertRaisesRegex(Conflict, "active_children"):
                archive(self.editor, Target.of(parent))
        archived = archive(self.editor, Target.of(episode))
        self.assertEqual(window(episode.pk), "closed")
        self.assertIsNone(detail(self.episodes, episode.pk))
        restored = restore(self.editor, Target.of(archived))
        self.assertEqual((restored.slug, restored.status), ("cup", State.DRAFT))
        archive(self.editor, Target.of(season))
        archive(self.editor, Target.of(show))
        self.assertIsNone(detail(self.shows, "news"))

    def test_only_due_approved_revision_can_release_and_replay_is_inert(self):
        start = timezone.now() + timedelta(hours=1)
        item = self.schedule(self.show, start)
        target = Target.of(item)
        self.assertFalse(release_due(target, self.recheck))
        self.assertEqual(list(due()), [])
        with patch("django.utils.timezone.now", return_value=start):
            self.assertEqual(list(due()), [target])
            with self.assertRaises(PermissionDenied):
                release_due(target, deny)
            self.assertTrue(release_due(target, self.recheck))
            self.assertFalse(release_due(target, deny))
        self.assertEqual(PublicationIntent.objects.count(), 1)
        audit = PublicationAudit.objects.get(action="release_due")
        original = PublicationAudit.objects.get(action="schedule")
        self.assertEqual(audit.rights_ticket, original.rights_ticket)
        self.assertEqual(audit.actor_id, self.grant.actor_id)
        self.assertIsNone(detail(self.shows, item.pk))

    def test_due_batch_does_not_skip_siblings_or_revive_denied_grants(self):
        start = timezone.now() + timedelta(hours=1)
        self.publish(self.show)
        for i in range(4):
            self.schedule(self.make(self.draft(f"game-{i}")), start)
        with patch("django.utils.timezone.now", return_value=start):
            targets = due(batch_size=1)
            with self.assertRaises(PermissionDenied):
                release_due(next(targets), deny)
            for target in targets:
                self.assertTrue(release_due(target, self.recheck))
            self.assertEqual(len(list(due())), 1)
            self.assertEqual(len(page(self.episodes, viewer=self.viewer).results), 3)

    def test_cancellation_cannot_publish_a_later_revision(self):
        start = timezone.now() + timedelta(hours=1)
        old = Target.of(self.schedule(self.show, start))
        new = self.schedule(cancel(self.editor, old), start)
        with patch("django.utils.timezone.now", return_value=start):
            self.assertFalse(release_due(old, self.recheck))
            self.assertTrue(release_due(Target.of(new), self.recheck))
        self.assertEqual(PublicationIntent.objects.count(), 1)

    def test_rollback_cannot_leak_visibility_or_audit(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.publish(self.show)
            self.assertEqual(PublicationIntent.objects.count(), 1)
            raise RuntimeError("abort")
        self.assertFalse(PublicationIntent.objects.exists())
        self.assertEqual(PublicationRevision.objects.count(), 1)
        self.assertEqual(PublicationAudit.objects.count(), 1)
        self.assertIsNone(detail(self.shows, self.show.pk))

    def test_release_windows_dont_depend_on_topics_and_protected_actions_stay_closed(self):
        self.publish(self.show)
        start = timezone.now()
        public = start + timedelta(days=1)
        topic = EditorialTopic.objects.create(slug="members", title="Members")
        early = self.publish(
            self.make(
                self.draft(
                    topic_id=topic.pk,
                    premium_available_at=start,
                    public_available_at=public,
                )
            )
        )
        self.assertEqual(window(early.pk), "premium")
        self.assertIsNone(detail(self.episodes, early.pk))
        for policy in (Visibility.MEMBERS, Visibility.ENTITLEMENT, Visibility.PLAN):
            draft = self.make(
                self.draft(
                    policy,
                    visibility=policy,
                    premium_available_at=start,
                    public_available_at=None,
                )
            )
            if policy == Visibility.PLAN:
                with self.assertRaisesRegex(Conflict, "plan_rule_unavailable"):
                    self.publish(draft)
                with self.assertRaisesRegex(Conflict, "plan_rule_unavailable"):
                    self.schedule(draft, public)
                self.assertEqual(window(draft.pk), "closed")
            else:
                self.publish(draft)
                self.assertEqual(window(draft.pk), "premium")
        with patch("django.utils.timezone.now", return_value=public):
            self.assertEqual(window(early.pk), "public")
            self.assertEqual(page(self.episodes, viewer=self.viewer).results, [early])
        with self.assertRaises(ValidationError):
            self.make(self.draft("invalid", premium_available_at=public))
        incomplete = self.make(self.draft("incomplete", public_available_at=None))
        with self.assertRaises(ValidationError):
            self.publish(incomplete)

    def test_iana_zone_and_offset_must_represent_a_real_future_wall_time(self):
        zone = "America/New_York"
        with patch("django.utils.timezone.now", return_value=datetime(2030, 1, 1, tzinfo=UTC)):
            for when in (
                "2029-01-01T12:00:00-05:00",
                "2030-03-10T02:30:00-05:00",
                "2030-11-03T01:30:00",
            ):
                with self.assertRaises(ValidationError):
                    Schedule(datetime.fromisoformat(when), zone).instant()
            first = Schedule(datetime.fromisoformat("2030-11-03T01:30:00-04:00"), zone)
            second = Schedule(datetime.fromisoformat("2030-11-03T01:30:00-05:00"), zone)
            self.assertEqual(second.instant() - first.instant(), timedelta(hours=1))
            result = release(
                self.editor, Target.of(self.show), rights_ticket=uuid4(), schedule=second
            )
            self.assertEqual(result.scheduled_for, second.instant())
            self.assertEqual(result.scheduled_zone, zone)

    def test_one_query_cards_and_details_and_scoped_cursor(self):
        self.publish(self.show)
        topic = EditorialTopic.objects.create(slug="roundup", title="Roundup")
        stamp = timezone.now()
        with patch("django.utils.timezone.now", return_value=stamp):
            items = [
                self.publish(self.make(self.draft(f"cup-{i}", topic_id=topic.pk))) for i in range(5)
            ]
        with self.assertNumQueries(1):
            first = collection(page(self.episodes, viewer=self.viewer, size=3))
        token = first["next_cursor"]
        self.assertTrue(token)
        self.assertEqual(first["results"][0]["topic"], "roundup")
        self.assertNotIn("description", first["results"][0])
        self.publish(self.make(self.draft("late")))
        with self.assertNumQueries(1):
            second = collection(page(self.episodes, viewer=self.viewer, size=3, cursor=token))
        self.assertIsNone(second["next_cursor"])
        self.assertEqual(
            [c["id"] for c in first["results"] + second["results"]],
            sorted([str(item.pk) for item in items], reverse=True),
        )
        with self.assertNumQueries(1):
            result = document(detail(self.episodes, items[0].pk))
        self.assertIn("description", result)
        self.assertTrue({"actor_id", "rights_ticket", "version", "asset"}.isdisjoint(result))
        for feed, viewer, size, bad in (
            (self.episodes, self.viewer, 3, token + "x"),
            (self.episodes, uuid4(), 3, token),
            (Feed("episode", uuid4()), self.viewer, 3, token),
            (self.shows, self.viewer, 3, token),
            (self.episodes, self.viewer, 4, token),
        ):
            with self.assertRaisesRegex(InvalidPage, "invalid_cursor"):
                page(feed, viewer=viewer, size=size, cursor=bad)
        with patch("django.utils.timezone.now", return_value=stamp + timedelta(minutes=16)):
            with self.assertRaisesRegex(InvalidPage, "invalid_cursor"):
                page(self.episodes, viewer=self.viewer, size=3, cursor=token)

    def test_show_season_and_empty_page_budgets_and_limits(self):
        self.publish(self.show)
        self.publish(self.make(SeasonDraft(self.show.pk, "spring", "Spring", 1)))
        for feed in (self.shows, Feed("season", self.show.pk)):
            with self.assertNumQueries(1):
                data = collection(page(feed, viewer=self.viewer))
            self.assertEqual(len(data["results"]), 1)
            with self.assertNumQueries(1):
                document(detail(feed, data["results"][0]["slug"]))
        self.assertEqual(
            collection(page(self.episodes, viewer=self.viewer, size=100)),
            {"results": [], "next_cursor": None},
        )
        for size in (0, 101, True):
            with self.assertRaisesRegex(InvalidPage, "invalid_page_size"):
                page(self.episodes, viewer=self.viewer, size=size)


class ConcurrentPublicationTests(CatalogueFixture, TransactionTestCase):
    def test_concurrent_delivery_has_one_publication_and_one_intent(self):
        start = timezone.now() + timedelta(minutes=10)
        target = Target.of(self.schedule(self.show, start))

        def deliver():
            return release_due(target, self.recheck)

        with patch("django.utils.timezone.now", return_value=start):
            self.assertCountEqual(parallel(deliver, deliver), [True, False])
        self.assertEqual(PublicationIntent.objects.count(), 1)
        self.assertEqual(PublicationAudit.objects.filter(action="release_due").count(), 1)

    def test_two_editors_compete_for_one_version(self):
        target = Target.of(self.show)

        def rename():
            try:
                replace_draft(self.editor, target, ShowDraft("news", "New title", "en"))
            except Conflict as exc:
                return str(exc)
            return "committed"

        self.assertCountEqual(parallel(rename, rename), ["committed", "stale_version"])
        self.assertEqual(PublicationRevision.objects.count(), 2)


class CatalogueSchemaTests(TransactionTestCase):
    def test_empty_round_trip_and_refusal_to_dismantle_populated_catalogue(self):
        def migrate(target):
            MigrationExecutor(connection).migrate([("content", target)])

        tip = "0003_season_namespace"
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        migrate(None)
        self.assertNotIn(Show._meta.db_table, connection.introspection.table_names())
        migrate(tip)
        item = Show.objects.create(slug="held", title="Held", language="en")
        with self.assertRaisesRegex(DatabaseError, "Preserve populated catalogue"):
            migrate(None)
        self.assertTrue(Show.objects.filter(pk=item.pk).exists())
        applied = MigrationExecutor(connection).loader.applied_migrations
        self.assertIn(("content", tip), applied)
