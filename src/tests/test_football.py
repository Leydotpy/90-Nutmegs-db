from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, TransactionTestCase

from domains.football import facts as f
from domains.football.imports import accept, pull, resolve
from domains.football.models import (
    Entity,
    EventKind,
    Fixture,
    Kind,
    MatchEvent,
    Observation,
    ProjectionRepair,
    Side,
    Status,
)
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
        self.assertCountEqual(renamed.aliases.values_list("normalized", flat=True), ["tigers", "town"])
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

    def test_timezone_and_fixture_progression(self):
        for bad in (replace(self.game, kickoff=NOW.replace(tzinfo=None)), replace(self.game, name=" ")):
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
