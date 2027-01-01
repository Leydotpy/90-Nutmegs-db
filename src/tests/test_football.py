from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from api.v1 import catalogue, football
from domains.content import selectors as content
from domains.content.commands import EpisodeDraft, Mandate, ShowDraft
from domains.content.models import Ownership, Show, Visibility
from domains.content.services import Target, archive, create_platform, release
from domains.football import facts as f
from domains.football.editorial import Edit, add_alias, correct, link, resume_source, transfer
from domains.football.imports import accept, pull, resolve
from domains.football.models import (
    ContentFootballLink,
    Entity,
    EventKind,
    Fixture,
    Kind,
    MatchEvent,
    Observation,
    ProjectionRepair,
    Role,
    Side,
    SquadMembership,
    Status,
)
from domains.football.selectors import Feed, InvalidPage, detail, linked, page, resolve_alias
from tests.test_public_accounts import parallel

NOW = datetime(2026, 7, 1, 14, tzinfo=UTC)


def record(key, facts, revision=1):
    return f.Record(key, revision, NOW + timedelta(minutes=revision), facts)


def ingest(key, facts, revision=1):
    return accept("league", record(key, facts, revision))


class FootballFixture:
    def setUp(self):
        super().setUp()
        self.region = ingest("1", f.RegionData("West"))
        self.country = ingest("1", f.CountryData("Country", self.region.pk))
        cup = ingest("1", f.CompetitionData("Cup", self.region.pk))
        self.season = ingest(
            "1", f.SeasonData("2026", cup.pk, date(2026, 1, 1), date(2026, 12, 31))
        )
        self.club = f.TeamData("Tigers", self.country.pk, Side.CLUB)
        self.home = ingest("0", self.club)
        self.away = ingest("1", replace(self.club, name="Lions"))
        self.third = ingest("2", replace(self.club, name="Bears"))
        self.player = ingest("1", f.PersonData("Keeper", self.country.pk))
        self.game = f.FixtureData(
            "Final", NOW, Status.SCHEDULED, self.home.pk, self.away.pk, self.season.pk
        )
        self.fixture = ingest("1", self.game)
        self.goal = f.EventData(
            "Goal", self.fixture.pk, EventKind.GOAL, 8, self.home.pk, self.player.pk
        )


class ImportTests(FootballFixture, TestCase):
    def test_namespaced_ids_and_renames(self):
        other = accept("wire", record("0", self.club))
        self.assertNotEqual(other.pk, self.home.pk)
        self.assertEqual(resolve("league", Kind.TEAM, "0"), self.home.pk)
        renamed = ingest("0", replace(self.club, name="Town"), 3)
        self.assertEqual(renamed.pk, self.home.pk)
        self.assertEqual(ingest("0", self.club).name, "Town")
        self.assertCountEqual(
            renamed.aliases.values_list("normalized", flat=True), ["tigers", "town"]
        )
        with self.assertRaisesRegex(f.Conflict, "stale_observation"):
            ingest("0", self.club, 2)
        with self.assertRaisesRegex(f.Conflict, "team_type_conflict"):
            ingest("0", replace(self.club, side=Side.NATIONAL), 4)

    def test_source_event_replay_and_correction(self):
        event = ingest("score-9", self.goal)
        self.assertEqual(ingest("score-9", self.goal).pk, event.pk)
        correction = replace(self.goal, minute=9)
        with self.assertRaisesRegex(f.Conflict, "source_revision_conflict"):
            ingest("score-9", correction)
        fixed = ingest("score-9", correction, 2)
        self.assertEqual((fixed.pk, fixed.minute), (event.pk, 9))
        self.assertEqual(MatchEvent.objects.filter(fixture=self.fixture).count(), 1)
        self.assertEqual(fixed.source_time, NOW + timedelta(minutes=2))
        self.assertEqual(
            list(fixed.observations.order_by("revision").values_list("facts__minute", flat=True)),
            [8, 9],
        )
        self.assertEqual(ProjectionRepair.objects.filter(entity=event).count(), 2)
        another = ingest("2", self.game)
        with self.assertRaisesRegex(f.Conflict, "event_fixture_conflict"):
            ingest("score-9", replace(self.goal, fixture_id=another.pk), 3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Observation.objects.filter(entity=fixed).update(facts={})

    def test_teams_and_event_parent_are_guarded_in_both_directions(self):
        with self.assertRaises(ValidationError):
            ingest("2", replace(self.game, away_id=self.home.pk))
        with self.assertRaises(ValidationError):
            ingest("2", replace(self.game, away_id=None, status=Status.LIVE))
        with self.assertRaises(IntegrityError):
            ingest("foreign", replace(self.goal, team_id=self.third.pk))
        self.assertFalse(Entity.objects.filter(source_id="foreign").exists())
        event = ingest("score", self.goal)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MatchEvent.objects.filter(pk=event.pk).update(team=self.third)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Fixture.objects.filter(pk=self.fixture.pk).update(home=self.third)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.filter(pk=event.pk).update(source_id="different", version=2)

    def test_invalid_envelopes_and_naive_source_instants_are_rejected(self):
        valid = record("0", self.club, 2)
        for item in [
            replace(valid, source_id=" "),
            replace(valid, source_id="x\x00"),
            replace(valid, revision=True),
            replace(valid, revision=2**63),
            replace(valid, source_time=NOW.replace(tzinfo=None)),
        ]:
            with self.assertRaises(ValidationError):
                accept("league", item)
        with self.assertRaises(ValidationError):
            accept("other/provider", valid)
        with self.assertRaises(transaction.TransactionManagementError):
            pull("league", object())
        self.assertEqual(self.home.observations.count(), 1)

    def test_timezone_and_fixture_progression(self):
        for bad in (
            replace(self.game, kickoff=NOW.replace(tzinfo=None)),
            replace(self.game, name=" "),
        ):
            with self.assertRaises(ValidationError):
                ingest("1", bad, 2)
        for state, revision in [(Status.POSTPONED, 2), (Status.LIVE, 3), (Status.FINISHED, 4)]:
            kickoff = datetime.fromisoformat("2026-07-01T19:30:00+03:00")
            match = ingest("1", replace(self.game, status=state, kickoff=kickoff), revision)
            self.assertEqual(match.kickoff, NOW + timedelta(hours=2, minutes=30))
        with self.assertRaisesRegex(f.Conflict, "invalid_fixture_transition"):
            ingest("1", self.game, 5)
        self.assertEqual(self.fixture.observations.count(), 4)


class DeliveryTests(TransactionTestCase):
    def test_first_delivery_serializes_and_deduplicates(self):
        def deliver():
            return ingest("1", f.RegionData("West")).pk

        self.assertEqual(len(set(parallel(deliver, deliver))), 1)
        self.assertEqual(Observation.objects.count(), 1)
        self.assertEqual(ProjectionRepair.objects.count(), 1)

    def test_concurrent_corrections_cannot_replace_the_same_revision(self):
        entity = ingest("1", f.RegionData("West"))

        def change():
            try:
                correct(uuid4, ref(entity), name="North")
            except f.Conflict as exc:
                return str(exc)
            return "committed"

        self.assertCountEqual(parallel(change, change), ["committed", "stale_version"])
        self.assertEqual(entity.corrections.count(), 1)
        self.assertEqual(ProjectionRepair.objects.count(), 2)

    def test_timeout_keeps_last_good_result_and_retry_recovers(self):
        before = ingest("1", f.RegionData("West"))

        class Source:
            failed = True

            def fetch(self, *, timeout_seconds):
                if timeout_seconds != 5.0:
                    raise AssertionError
                if self.failed:
                    raise TimeoutError
                return record("1", f.RegionData("North"), 2)

        source = Source()
        with self.assertRaises(f.Unavailable):
            pull("league", source)
        self.assertEqual(Entity.objects.get().name, "West")
        source.failed = False
        self.assertEqual(pull("league", source).pk, before.pk)
        self.assertEqual(Entity.objects.get().name, "North")


def ref(entity):
    return Edit(entity.pk, entity.version, uuid4())


class EditorialTests(FootballFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.actor = uuid4()

    def editor(self):
        return self.actor

    def test_corrections_preserve_history_and_override_only_selected_fields(self):
        edit = ref(self.fixture)
        revised = correct(self.editor, edit, kickoff=NOW + timedelta(days=1))
        audit = revised.corrections.get()
        self.assertEqual((audit.actor_id, audit.ticket), (self.actor, edit.ticket))
        with self.assertRaisesRegex(f.Conflict, "stale_version"):
            correct(self.editor, edit, name="Other")
        refreshed = ingest("1", replace(self.game, status=Status.POSTPONED), 2)
        self.assertEqual(refreshed.status, Status.POSTPONED)
        self.assertEqual(refreshed.kickoff, NOW + timedelta(days=1))
        self.assertEqual(refreshed.observations.get(revision=2).facts["kickoff"], NOW.isoformat())
        with self.assertRaises(IntegrityError), transaction.atomic():
            revised.corrections.all().delete()

    def test_resume_only_one_protected_field_from_latest_accepted_observation(self):
        correct(self.editor, ref(self.fixture), name="Editorial", kickoff=NOW + timedelta(days=2))
        latest = ingest("1", replace(self.game, name="Provider"), 2)
        with self.assertRaises(ValidationError):
            ingest("1", replace(self.game, name="x" * 181), 3)
        restored = resume_source(self.editor, ref(latest), "kickoff")
        self.assertEqual((restored.name, restored.kickoff), ("Editorial", NOW))
        self.assertEqual(restored.corrections.get(action="resume").changes["revision"], 2)
        with self.assertRaisesRegex(f.Conflict, "no_such_override"):
            resume_source(self.editor, ref(restored), "provider")
        now = ingest("1", replace(self.game, kickoff=NOW + timedelta(hours=1)), 3)
        self.assertEqual((now.name, now.kickoff), ("Editorial", NOW + timedelta(hours=1)))

    def test_named_alias_is_idempotent_and_canonical_name_is_protected(self):
        team = add_alias(self.editor, ref(self.home), "TFC")
        same = add_alias(self.editor, ref(team), "  ｔfc ")
        self.assertEqual(same.version, team.version)
        team = correct(self.editor, ref(team), name="Town")
        refreshed = ingest("0", replace(self.club, name="Unreviewed"), 3)
        self.assertEqual(refreshed.name, team.name)
        self.assertCountEqual(
            team.aliases.values_list("normalized", flat=True), ["tigers", "tfc", "town"]
        )
        with self.assertRaises(ValidationError):
            correct(self.editor, ref(refreshed), minute=1)
        with self.assertRaises(ValidationError):
            correct(self.editor, ref(refreshed), name=" ")
        self.assertEqual(team.corrections.count(), 2)

    def test_roles_and_national_team_can_coexist_with_a_club_transfer(self):
        def move(person, team, days, role=Role.PLAYER):
            return transfer(
                self.editor,
                ref(person),
                team_id=team.pk,
                starts_at=NOW + timedelta(days=days),
                role=role,
            )

        national = ingest("4", replace(self.club, side=Side.NATIONAL))
        person = move(self.player, self.home, 0)
        person = move(person, national, 0)
        person = move(person, self.away, 0, Role.COACH)
        person = move(person, self.away, 1)
        self.assertEqual(move(person, self.away, 1).version, person.version)
        self.assertEqual(person.stints.filter(ends_at=None).count(), 3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            person.stints.all().delete()
        self.assertEqual(person.stints.get(team=self.home).ends_at, NOW + timedelta(days=1))
        with self.assertRaisesRegex(f.Conflict, "backdated_transfer"):
            move(person, self.home, 0)
        with self.assertRaisesRegex(f.Conflict, "simultaneous_transfer"):
            move(person, self.home, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SquadMembership.objects.create(
                person=person, team=self.third, role=Role.PLAYER, starts_at=NOW
            )

    def test_deny_unauthorized_edits_and_rollback_audit(self):
        def denied():
            raise PermissionDenied

        with self.assertRaises(PermissionDenied):
            correct(denied, ref(self.home), name="Change")
        self.assertFalse(self.home.corrections.exists())


class BrowseTests(FootballFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.viewer = uuid4()

    def test_cards_and_competition_fixture_filters_are_bounded(self):
        ingest("2", replace(self.game, season_id=None))
        feed = Feed(
            Kind.FIXTURE,
            competition_id=self.season.competition_id,
            team_id=self.away.pk,
            status=Status.SCHEDULED,
            since=NOW,
            until=NOW + timedelta(hours=1),
        )
        with self.assertNumQueries(1):
            result = football.collection(page(feed, viewer=self.viewer))
        self.assertEqual(
            result,
            {
                "results": [
                    {
                        "id": str(self.fixture.pk),
                        "kind": "fixture",
                        "name": "Final",
                        "season_id": str(self.season.pk),
                        "home_id": str(self.home.pk),
                        "away_id": str(self.away.pk),
                        "kickoff": "2026-07-01T14:00:00Z",
                        "status": "scheduled",
                    }
                ],
                "next_cursor": None,
            },
        )
        self.assertEqual(page(replace(feed, until=NOW, since=None), viewer=self.viewer).results, [])
        with self.assertNumQueries(1):
            info = football.document(detail(Kind.FIXTURE, self.fixture.pk))
        self.assertEqual(info, result["results"][0])
        for kind in Kind:
            with self.assertNumQueries(1):
                cards = football.collection(page(Feed(kind), viewer=self.viewer))
            for card in cards["results"]:
                self.assertTrue({"id", "kind", "name"} <= set(card))
                self.assertFalse({"source_time", "provider", "source_id", "overrides"} & set(card))

    def test_league_country_is_distinct_from_regional_competition(self):
        league = ingest("league", f.CompetitionData("First", country_id=self.country.pk))
        club = ingest("team", replace(self.club, league_id=league.pk))
        feed = Feed(Kind.COMPETITION, country_id=self.country.pk)
        self.assertEqual(page(feed, viewer=self.viewer).results, [league])
        regional = Feed(Kind.COMPETITION, region_id=self.region.pk)
        self.assertEqual(len(page(regional, viewer=self.viewer).results), 2)
        teams = Feed(Kind.TEAM, competition_id=league.pk)
        self.assertEqual(page(teams, viewer=self.viewer).results, [club])
        with self.assertRaises(ValidationError):
            ingest("other", f.CompetitionData("Both", self.region.pk, self.country.pk))
        with self.assertRaises(ValidationError):
            ingest("national", replace(self.club, side=Side.NATIONAL, league_id=league.pk))

    def test_alias_collision_requires_unambiguous_context(self):
        add_alias(lambda: uuid4(), ref(self.home), "United")
        national = ingest("4", replace(self.club, name="United", side=Side.NATIONAL))
        feed = Feed(Kind.TEAM, alias="  UNITED ")
        with self.assertRaisesRegex(f.Conflict, "ambiguous_alias"):
            resolve_alias(feed)
        self.assertEqual(resolve_alias(replace(feed, side=Side.NATIONAL)), national)
        self.assertIsNone(resolve_alias(replace(feed, alias="unite")))
        self.assertEqual(resolve_alias(replace(feed, side=Side.CLUB)), self.home)

    def test_as_of_roster_is_half_open_and_role_specific(self):
        def move(person, team, start):
            return transfer(
                lambda: self.viewer, ref(person), team_id=team.pk, role=Role.PLAYER, starts_at=start
            )

        player = move(self.player, self.home, NOW - timedelta(days=1))
        move(player, self.away, NOW)
        feed = Feed(Kind.PERSON, team_id=self.home.pk, role=Role.PLAYER, as_of=NOW)
        self.assertFalse(page(feed, viewer=self.viewer).results)
        with self.assertNumQueries(1):
            roster = page(replace(feed, team_id=self.away.pk), viewer=self.viewer)
        self.assertEqual(roster.results, [player])
        previous = replace(feed, as_of=NOW - timedelta(seconds=1))
        self.assertEqual(page(previous, viewer=self.viewer).results, [player])
        self.assertFalse(page(replace(previous, role=Role.MANAGER), viewer=self.viewer).results)

    def test_event_reversal_and_editorial_withdrawal_remove_public_results(self):
        event = ingest("evt", self.goal)
        feed = Feed(Kind.EVENT, fixture_id=self.fixture.pk, person_id=self.player.pk)
        self.assertEqual(page(feed, viewer=self.viewer).results, [event])
        revision = ingest("evt", replace(self.goal, retracted=True), 2)
        self.assertIsNone(detail(Kind.EVENT, event.pk))
        self.assertFalse(page(feed, viewer=self.viewer).results)
        live = ingest("evt", replace(self.goal, minute=10), 3)
        self.assertEqual(football.document(detail(Kind.EVENT, live.pk))["minute"], 10)
        correct(lambda: self.viewer, ref(live), minute=9, retracted=True)
        ingest("evt", self.goal, 4)
        self.assertIsNone(resolve_alias(Feed(Kind.EVENT, alias="Goal")))
        self.assertEqual(revision.observations.count(), 4)

    def test_pages_reject_wrong_context_expiry_and_invalid_filters(self):
        feed = Feed(Kind.TEAM, country_id=self.country.pk)
        first = page(feed, viewer=self.viewer, size=2)
        cursor = first.next_cursor
        self.assertIsNotNone(cursor)
        ingest("5", replace(self.club, name="Late"))
        last = page(feed, viewer=self.viewer, size=2, cursor=cursor)
        self.assertIsNone(last.next_cursor)
        self.assertCountEqual(first.results + last.results, [self.home, self.away, self.third])
        for scope, viewer, size, token in [
            (feed, uuid4(), 2, cursor),
            (feed, self.viewer, 1, cursor),
            (replace(feed, side=Side.CLUB), self.viewer, 2, cursor),
            (feed, self.viewer, 2, cursor + "!"),
        ]:
            with self.assertRaisesRegex(InvalidPage, "invalid_cursor"):
                page(scope, viewer=viewer, size=size, cursor=token)
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(hours=1)):
            with self.assertRaisesRegex(InvalidPage, "invalid_cursor"):
                page(feed, viewer=self.viewer, size=2, cursor=cursor)
        with self.assertRaisesRegex(InvalidPage, "invalid_filter"):
            Feed(Kind.TEAM, season_id=self.season.pk)
        with self.assertRaisesRegex(InvalidPage, "invalid_filter"):
            Feed(Kind.FIXTURE, since=NOW.replace(tzinfo=None))
        for size in [True, 0, 101]:
            with self.assertRaisesRegex(InvalidPage, "invalid_page_size"):
                page(feed, viewer=self.viewer, size=size)


class LinkTests(FootballFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.grant = Mandate(uuid4(), uuid4(), 1)
        self.show = self.publish(self.make(ShowDraft("news", "News", "en")))
        self.feed = content.Feed("episode", self.show.pk)
        self.draft = EpisodeDraft(
            self.show.pk, "cup", "Cup", Visibility.PUBLIC, public_available_at=timezone.now()
        )

    def editor(self):
        return self.grant.actor_id

    def catalogue(self):
        return self.grant

    def make(self, draft):
        return create_platform(self.catalogue, draft, key=uuid4())

    def publish(self, item):
        return release(self.catalogue, Target.of(item), rights_ticket=uuid4())

    def set_link(self, entity, item, linked=True):
        return link(self.editor, ref(entity), self.catalogue, Target.of(item), linked=linked)

    def test_public_links_recheck_catalogue_and_withdrawal(self):
        episode = self.publish(self.make(self.draft))
        hidden = self.make(replace(self.draft, slug="draft"))
        paid = self.publish(
            self.make(
                replace(
                    self.draft,
                    slug="paid",
                    visibility=Visibility.MEMBERS,
                    premium_available_at=timezone.now(),
                    public_available_at=None,
                )
            )
        )
        event = ingest("evt", self.goal)
        for item in (episode, hidden, paid, self.show):
            event = self.set_link(event, item)
        self.assertEqual(self.set_link(event, self.show).version, event.version)
        with self.assertNumQueries(1):
            data = catalogue.collection(linked(event.pk, self.feed, viewer=uuid4()))
        self.assertEqual([x["id"] for x in data["results"]], [str(episode.pk)])
        shows = content.Feed("show")
        self.assertEqual(linked(event.pk, shows, viewer=uuid4()).results, [self.show])
        event = self.set_link(event, self.show, linked=False)
        self.assertFalse(linked(event.pk, shows, viewer=uuid4()).results)
        ingest("evt", replace(self.goal, retracted=True), 2)
        self.assertFalse(linked(event.pk, self.feed, viewer=uuid4()).results)
        self.set_link(self.home, episode)
        archive(self.catalogue, Target.of(episode))
        archive(self.catalogue, Target.of(paid))
        archive(self.catalogue, Target.of(self.show))
        self.assertFalse(linked(self.home.pk, self.feed, viewer=uuid4()).results)
        with self.assertRaises(PermissionDenied):
            self.set_link(self.away, episode)

    def test_link_cursor_is_bound_to_entity_and_cannot_expand_to_unfiltered_feed(self):
        home = self.home
        for slug in ("report", "analysis"):
            episode = self.publish(self.make(replace(self.draft, slug=slug)))
            home = self.set_link(home, episode)
        viewer = uuid4()
        first = linked(home.pk, self.feed, viewer=viewer, size=1)
        self.assertIsNotNone(first.next_cursor)
        options = {"viewer": viewer, "size": 1, "cursor": first.next_cursor}
        self.assertEqual(len(linked(home.pk, self.feed, **options).results), 1)
        with self.assertRaisesRegex(content.InvalidPage, "invalid_cursor"):
            linked(self.away.pk, self.feed, **options)
        with self.assertRaisesRegex(content.InvalidPage, "invalid_cursor"):
            content.page(self.feed, **options)

    def test_two_independent_authorities_and_typed_foreign_keys(self):
        episode = self.make(self.draft)
        foreign = Show.objects.create(
            ownership=Ownership.ORGANIZATION, title="Private", slug="private", language="en"
        )
        with self.assertRaises(PermissionDenied):
            self.set_link(self.home, foreign)
        with self.assertRaises(PermissionDenied):
            link(uuid4, ref(self.home), self.catalogue, Target.of(self.show), linked=True)
        other = self.make(ShowDraft("other", "Other", "en"))
        wrong = replace(Target.of(episode), show_id=other.pk)
        with self.assertRaises(PermissionDenied):
            link(self.editor, ref(self.home), self.catalogue, wrong, linked=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ContentFootballLink.objects.create(entity=self.home, episode=episode, show=self.show)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ContentFootballLink.objects.create(entity=self.home)
        self.assertFalse(self.home.links.exists())


class FootballSchemaTests(TransactionTestCase):
    def test_empty_round_trip_and_populated_refusal(self):
        def migrate(target):
            MigrationExecutor(connection).migrate([("football", target)])

        tip = "0003_geography"
        # Rolling back football also removes dependent tables such as library follows.
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()

        def restore_graph():
            MigrationExecutor(connection).migrate(leaves)
            applied = MigrationExecutor(connection).loader.applied_migrations
            self.assertTrue(set(leaves).issubset(applied))

        self.addCleanup(restore_graph)
        migrate(None)
        self.assertNotIn(Entity._meta.db_table, connection.introspection.table_names())
        migrate(tip)
        item = ingest("1", f.RegionData("West"))
        with self.assertRaisesRegex(DatabaseError, "Preserve populated football"):
            migrate(None)
        self.assertTrue(Entity.objects.filter(pk=item.pk).exists())
        self.assertIn(("football", tip), MigrationExecutor(connection).loader.applied_migrations)
