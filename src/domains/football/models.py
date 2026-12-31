from uuid import uuid4

from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Kind(models.TextChoices):
    REGION = "region"
    COUNTRY = "country"
    COMPETITION = "competition"
    SEASON = "competitionseason"
    TEAM = "team"
    PERSON = "person"
    FIXTURE = "fixture"
    EVENT = "matchevent"


class Entity(models.Model):
    """One typed UUID and one authoritative source key, independent of spelling."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    kind = models.CharField(max_length=20, choices=Kind)
    name = models.CharField(max_length=180)
    provider = models.SlugField(max_length=48)
    source_id = models.CharField(max_length=128)
    source_revision = models.PositiveBigIntegerField()
    source_time = models.DateTimeField()
    version = models.PositiveBigIntegerField(default=1)
    overrides = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        permissions = [("curate_football", "Curate accepted football facts")]
        constraints = [
            models.UniqueConstraint(
                fields=("provider", "kind", "source_id"), name="football_source_key"
            ),
            models.CheckConstraint(
                condition=Q(kind__in=Kind.values, version__gt=0)
                & ~Q(name="")
                & ~Q(provider="")
                & ~Q(source_id=""),
                name="football_valid_entity",
            ),
        ]
        indexes = [models.Index(fields=["kind", "-created_at", "-id"], name="football_browse")]


class Region(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_region",
    )


class Country(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_country",
    )
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="countries")


class Competition(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_competition",
    )
    region = models.ForeignKey(
        Region, on_delete=models.PROTECT, related_name="competitions", null=True, blank=True
    )
    country = models.ForeignKey(
        Country, on_delete=models.PROTECT, related_name="competitions", null=True, blank=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(country__isnull=False, region__isnull=True)
                | Q(country__isnull=True, region__isnull=False),
                name="football_competition_scope",
            )
        ]


class CompetitionSeason(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_competitionseason",
    )
    competition = models.ForeignKey(Competition, on_delete=models.PROTECT, related_name="seasons")
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_on__gt=F("starts_on")), name="football_season_dates"
            )
        ]


class Side(models.TextChoices):
    CLUB = "club"
    NATIONAL = "national"


class Team(Entity):
    entity_ptr = models.OneToOneField(
        Entity, parent_link=True, primary_key=True, on_delete=models.CASCADE, related_name="as_team"
    )
    country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name="teams")
    side = models.CharField(max_length=12, choices=Side)
    league = models.ForeignKey(
        Competition, on_delete=models.PROTECT, related_name="teams", null=True, blank=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(side__in=Side.values), name="football_team_side"),
            models.CheckConstraint(
                condition=Q(league__isnull=True) | Q(side=Side.CLUB), name="football_club_league"
            ),
        ]


class Person(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_person",
    )
    country = models.ForeignKey(
        Country, on_delete=models.PROTECT, related_name="people", null=True, blank=True
    )


class Role(models.TextChoices):
    PLAYER = "player"
    MANAGER = "manager"
    COACH = "coach"
    STAFF = "staff"


class SquadMembership(models.Model):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="stints")
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="stints")
    role = models.CharField(max_length=12, choices=Role)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=Role.values)
                & (Q(ends_at__isnull=True) | Q(ends_at__gt=F("starts_at"))),
                name="football_stint_period",
            ),
            models.UniqueConstraint(
                fields=("person", "team", "role", "starts_at"), name="football_stint_key"
            ),
        ]
        indexes = [models.Index(fields=["person", "role", "-starts_at"], name="football_stints")]


class Status(models.TextChoices):
    SCHEDULED = "scheduled"
    POSTPONED = "postponed"
    LIVE = "live"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class Fixture(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_fixture",
    )
    season = models.ForeignKey(
        CompetitionSeason, null=True, blank=True, on_delete=models.PROTECT, related_name="fixtures"
    )
    home = models.ForeignKey(
        Team, null=True, blank=True, on_delete=models.PROTECT, related_name="home_games"
    )
    away = models.ForeignKey(
        Team, null=True, blank=True, on_delete=models.PROTECT, related_name="away_games"
    )
    kickoff = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(home__isnull=True) | Q(away__isnull=True) | ~Q(home=F("away")),
                name="football_distinct_sides",
            ),
            models.CheckConstraint(
                condition=Q(status__in=Status.values)
                & (
                    ~Q(status__in=[Status.LIVE, Status.FINISHED])
                    | Q(home__isnull=False, away__isnull=False)
                ),
                name="football_fixture_state",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "kickoff"], name="football_kickoff"),
            models.Index(fields=["season", "kickoff"], name="football_schedule"),
        ]


class EventKind(models.TextChoices):
    GOAL = "goal"
    CARD = "card"
    SUBSTITUTION = "substitution"
    PERIOD = "period"


class MatchEvent(Entity):
    entity_ptr = models.OneToOneField(
        Entity,
        parent_link=True,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="as_matchevent",
    )
    fixture = models.ForeignKey(Fixture, on_delete=models.PROTECT, related_name="incidents")
    event_kind = models.CharField(max_length=16, choices=EventKind)
    minute = models.PositiveSmallIntegerField()
    team = models.ForeignKey(Team, on_delete=models.PROTECT, null=True, blank=True)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, null=True, blank=True)
    retracted = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(event_kind__in=EventKind.values)
                & (Q(event_kind=EventKind.PERIOD) | Q(team__isnull=False)),
                name="football_event_kind",
            )
        ]
        indexes = [
            models.Index(fields=["fixture", "retracted", "minute"], name="football_timeline")
        ]


class Alias(models.Model):
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="aliases")
    spelling = models.CharField(max_length=180)
    normalized = models.CharField(max_length=540, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("entity", "normalized"), name="football_alias_key")
        ]


class Observation(models.Model):
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="observations")
    revision = models.PositiveBigIntegerField()
    source_time = models.DateTimeField()
    received_at = models.DateTimeField(default=timezone.now)
    facts = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("entity", "revision"), name="football_observation_key")
        ]


class EditorialCorrection(models.Model):
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="corrections")
    version = models.PositiveBigIntegerField()
    actor_id = models.UUIDField()
    ticket = models.UUIDField()
    correlation_id = models.UUIDField(default=uuid4)
    action = models.CharField(max_length=16)
    changes = models.JSONField()
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("entity", "version"), name="football_correction")
        ]


class ContentFootballLink(models.Model):
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="links")
    show = models.ForeignKey("content.Show", on_delete=models.PROTECT, null=True, blank=True)
    episode = models.ForeignKey("content.Episode", on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(show__isnull=False, episode__isnull=True)
                | Q(show__isnull=True, episode__isnull=False),
                name="football_content_target",
            ),
            models.UniqueConstraint(fields=("entity", "show"), name="football_show_link"),
            models.UniqueConstraint(fields=("entity", "episode"), name="football_episode_link"),
        ]


class ProjectionRepair(models.Model):
    """Durable invalidation intent. The reviewed v1 transport has no football payload."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("entity", "version"), name="football_repair")
        ]
