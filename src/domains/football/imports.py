"""Receive one typed observation. No external reads during a write transaction."""

import re
from datetime import datetime
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import connection, transaction

from . import facts
from .facts import Conflict, Provider, Record, Unavailable, checked_spelling, instant, snapshot
from .models import (
    Alias,
    Competition,
    CompetitionSeason,
    Country,
    Entity,
    Fixture,
    MatchEvent,
    Observation,
    Person,
    ProjectionRepair,
    Region,
    Status,
    Team,
)

MODELS: dict[type, type[Entity]] = {
    facts.RegionData: Region,
    facts.CountryData: Country,
    facts.CompetitionData: Competition,
    facts.SeasonData: CompetitionSeason,
    facts.TeamData: Team,
    facts.PersonData: Person,
    facts.FixtureData: Fixture,
    facts.EventData: MatchEvent,
}
TYPES = {model.__name__.lower(): model for model in MODELS.values()}

# A missed live or postponement update must not prevent ingest of the final result.
NEXT = {
    Status.SCHEDULED: set(Status),
    Status.POSTPONED: set(Status),
    Status.LIVE: {Status.LIVE, Status.POSTPONED, Status.FINISHED, Status.CANCELLED},
    Status.FINISHED: {Status.FINISHED},
    Status.CANCELLED: {Status.CANCELLED},
}


def remember(entity: Entity, name: str) -> None:
    Alias.objects.get_or_create(
        entity=entity, normalized=checked_spelling(name), defaults={"spelling": name}
    )


def save_change(item: Entity) -> None:
    item.version += 1
    item.full_clean(validate_unique=False)
    item.save()
    ProjectionRepair.objects.create(entity=item, version=item.version)


def _check_fields(item: Entity, fields: dict) -> None:
    if (
        isinstance(item, Fixture)
        and "status" not in item.overrides
        and fields["status"] not in NEXT[Status(item.status)]
    ):
        raise Conflict("invalid_fixture_transition")
    if isinstance(item, MatchEvent) and str(item.fixture_id) != fields["fixture_id"]:
        raise Conflict("event_fixture_conflict")
    if isinstance(item, Team) and item.side != fields["side"]:
        raise Conflict("team_type_conflict")
    if isinstance(item, CompetitionSeason) and str(item.competition_id) != fields["competition_id"]:
        raise Conflict("season_competition_conflict")


def _lock_key(provider: str, kind: str, source_id: str) -> None:
    # First delivery has no row to lock. The unique key remains the storage invariant.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            [f"football:{provider}:{kind}:{source_id}"],
        )


def _update(item: Entity, record: Record, stamp: datetime, values: dict) -> bool:
    existing = Observation.objects.filter(entity=item, revision=record.revision).first()
    if existing:
        if existing.source_time != stamp or existing.facts != values:
            raise Conflict("source_revision_conflict")
        return False
    if record.revision < item.source_revision:
        raise Conflict("stale_observation")
    _check_fields(item, values)
    for field, value in values.items():
        if field not in item.overrides:
            setattr(item, field, value)
    item.source_revision = record.revision
    item.source_time = stamp
    save_change(item)
    return True


@transaction.atomic
def accept(provider: str, record: Record) -> Entity:
    """Provider is the verified adapter namespace. Source IDs are opaque, including '0'."""
    if (
        not isinstance(provider, str)
        or not re.fullmatch("[a-z][a-z0-9-]{0,47}", provider)
        or not isinstance(record.source_id, str)
        or not record.source_id.strip()
        or record.source_id != record.source_id.strip()
        or "\x00" in record.source_id
        or len(record.source_id) > 128
        or type(record.revision) is not int
        or not 0 <= record.revision <= 2**63 - 1
    ):
        raise ValidationError("Invalid source key or revision.")
    stamp = instant(record.source_time)
    model = MODELS.get(type(record.facts))
    if model is None:
        raise ValidationError("Unknown fact type.")
    kind = model.__name__.lower()
    values = snapshot(record.facts)
    _lock_key(provider, kind, record.source_id)
    if isinstance(record.facts, facts.EventData):
        # Lock the parent before the event on both ingest and correction paths.
        Fixture.objects.select_for_update().get(pk=record.facts.fixture_id)
    item = (
        model.objects.select_for_update()
        .filter(provider=provider, kind=kind, source_id=record.source_id)
        .first()
    )
    if item is None:
        item = model(
            provider=provider,
            kind=kind,
            source_id=record.source_id,
            source_revision=record.revision,
            source_time=stamp,
            **values,
        )
        item.full_clean(exclude={"entity_ptr"}, validate_unique=False)
        item.save(force_insert=True)
        ProjectionRepair.objects.create(entity=item, version=item.version)
    elif not _update(item, record, stamp, values):
        return item
    remember(item, item.name)
    Observation.objects.create(
        entity=item, revision=record.revision, source_time=stamp, facts=values
    )
    return item


def resolve(provider: str, kind: str, source_id: str) -> UUID:
    return Entity.objects.get(provider=provider, kind=kind, source_id=source_id).pk


def pull(provider: str, adapter: Provider) -> Entity:
    if connection.in_atomic_block:
        raise transaction.TransactionManagementError("Fetch outside the transaction.")
    try:
        record = adapter.fetch(timeout_seconds=5.0)
    except OSError as exc:
        raise Unavailable("Provider read failed.") from exc
    return accept(provider, record)
