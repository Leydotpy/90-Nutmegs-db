"""The provider adapter resolves references to canonical UUIDs before submission."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Protocol
from unicodedata import normalize
from uuid import UUID

from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import EventKind, Side, Status


class Conflict(Exception):
    """A record cannot supersede the current decision without review."""


class Unavailable(Exception):
    """A bounded provider read failed. Leave accepted state intact."""


@dataclass(frozen=True)
class RegionData:
    name: str


@dataclass(frozen=True)
class CountryData:
    name: str
    region_id: UUID


@dataclass(frozen=True)
class CompetitionData:
    name: str
    region_id: UUID | None = None
    country_id: UUID | None = None


@dataclass(frozen=True)
class SeasonData:
    name: str
    competition_id: UUID
    starts_on: date
    ends_on: date


@dataclass(frozen=True)
class TeamData:
    name: str
    country_id: UUID
    side: Side
    league_id: UUID | None = None


@dataclass(frozen=True)
class PersonData:
    name: str
    country_id: UUID | None = None


@dataclass(frozen=True)
class FixtureData:
    name: str
    kickoff: datetime
    status: Status
    home_id: UUID | None
    away_id: UUID | None
    season_id: UUID | None = None


@dataclass(frozen=True)
class EventData:
    name: str
    fixture_id: UUID
    event_kind: EventKind
    minute: int
    team_id: UUID | None = None
    person_id: UUID | None = None
    retracted: bool = False


type Facts = (
    RegionData
    | CountryData
    | CompetitionData
    | SeasonData
    | TeamData
    | PersonData
    | FixtureData
    | EventData
)


@dataclass(frozen=True)
class Record:
    source_id: str
    revision: int
    source_time: datetime
    facts: Facts


class Provider(Protocol):
    def fetch(self, *, timeout_seconds: float) -> Record:
        """Return one verified observation or raise Unavailable."""
        ...


type Editor = Callable[[], UUID]


def spelling(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


def checked_spelling(value: str) -> str:
    if not isinstance(value, str) or len(value) > 180 or "\x00" in value:
        raise ValidationError("Invalid football name.")
    normalized = spelling(value)
    if not normalized or len(normalized) > 540:
        raise ValidationError("Invalid football name.")
    return normalized


def instant(value: datetime) -> datetime:
    if not isinstance(value, datetime) or timezone.is_naive(value):
        raise ValidationError("Supply an aware instant.")
    return value.astimezone(UTC)


def snapshot(facts: Facts) -> dict:
    # Even manually overridden fields must be valid before retaining a source revision.
    checked_spelling(facts.name)
    if isinstance(facts, SeasonData):
        if type(facts.starts_on) is not date or type(facts.ends_on) is not date:
            raise ValidationError("Expected season dates.")
    if isinstance(facts, FixtureData):
        instant(facts.kickoff)
        if facts.status not in Status.values:
            raise ValidationError("Invalid fixture status.")
    if isinstance(facts, EventData):
        if (
            type(facts.minute) is not int
            or not 0 <= facts.minute <= 32767
            or type(facts.retracted) is not bool
        ):
            raise ValidationError("Invalid match event.")
    result = asdict(facts)
    for field, value in result.items():
        if field.endswith("_id") and value is not None and not isinstance(value, UUID):
            raise ValidationError("Use a canonical UUID.")
        if isinstance(value, datetime):
            result[field] = instant(value).isoformat()
        elif isinstance(value, date):
            result[field] = value.isoformat()
        elif isinstance(value, UUID):
            result[field] = str(value)
    return result
