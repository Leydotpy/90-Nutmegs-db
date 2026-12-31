"""Read canonical public facts without consulting a provider or implying access."""

import hashlib
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from uuid import UUID

from django.core import signing
from django.db.models import Q, QuerySet
from django.utils import timezone

from domains.content import selectors as catalogue

from .facts import Conflict, instant, spelling
from .imports import TYPES
from .models import ContentFootballLink, Entity, Kind, Role, Side, SquadMembership, Status

TTL = timedelta(minutes=15)
SALT = "football.browse.v1"
FILTERS = {
    Kind.REGION: set(),
    Kind.COUNTRY: {"region_id"},
    Kind.COMPETITION: {"region_id", "country_id"},
    Kind.SEASON: {"competition_id"},
    Kind.TEAM: {"country_id", "side", "competition_id"},
    Kind.PERSON: {"country_id", "team_id", "role", "as_of"},
    Kind.FIXTURE: {"competition_id", "season_id", "team_id", "status", "since", "until"},
    Kind.EVENT: {"fixture_id", "team_id", "person_id"},
}


class InvalidPage(ValueError):
    pass


@dataclass(frozen=True)
class Feed:
    kind: Kind
    alias: str | None = None
    region_id: UUID | None = None
    country_id: UUID | None = None
    competition_id: UUID | None = None
    season_id: UUID | None = None
    team_id: UUID | None = None
    fixture_id: UUID | None = None
    person_id: UUID | None = None
    side: Side | None = None
    role: Role | None = None
    as_of: datetime | None = None
    status: Status | None = None
    since: datetime | None = None
    until: datetime | None = None

    def __post_init__(self) -> None:
        if self.kind not in FILTERS:
            raise InvalidPage("invalid_filter")
        for field in fields(self):
            value = getattr(self, field.name)
            if value is None or field.name in {"kind", "alias"}:
                continue
            if field.name not in FILTERS[self.kind] or (
                field.name.endswith("_id") and not isinstance(value, UUID)
            ):
                raise InvalidPage("invalid_filter")
        if (
            self.alias is not None
            and (
                not isinstance(self.alias, str) or len(self.alias) > 180 or not spelling(self.alias)
            )
            or self.side is not None
            and self.side not in Side.values
            or self.status is not None
            and self.status not in Status.values
            or self.role is not None
            and self.role not in Role.values
        ):
            raise InvalidPage("invalid_filter")
        for stamp in (self.since, self.until, self.as_of):
            if stamp is not None and (not isinstance(stamp, datetime) or timezone.is_naive(stamp)):
                raise InvalidPage("invalid_filter")
        if self.since and self.until and instant(self.since) >= instant(self.until):
            raise InvalidPage("invalid_filter")


@dataclass(frozen=True)
class Page:
    results: list[Entity]
    next_cursor: str | None


def _rows(feed: Feed, at: datetime) -> QuerySet[Entity]:
    rows = TYPES[feed.kind].objects.filter(created_at__lte=at)
    if feed.alias is not None:
        rows = rows.filter(aliases__normalized=spelling(feed.alias))
    # Filter only on the typed model for this feed. Never accept arbitrary ORM lookups.
    direct = {"country_id", "side", "season_id", "status", "fixture_id", "person_id"}
    for key in direct & FILTERS[feed.kind]:
        value = getattr(feed, key)
        if value is not None:
            rows = rows.filter(**{key: value})
    if feed.region_id:
        region = Q(region_id=feed.region_id)
        if feed.kind == Kind.COMPETITION:
            region |= Q(country__region_id=feed.region_id)
        rows = rows.filter(region)
    if feed.kind == Kind.SEASON and feed.competition_id:
        rows = rows.filter(Q(competition_id=feed.competition_id))
    if feed.kind == Kind.TEAM and feed.competition_id:
        rows = rows.filter(Q(league_id=feed.competition_id))
    if feed.kind == Kind.PERSON and (feed.team_id or feed.role or feed.as_of):
        when = feed.as_of or at
        squad = SquadMembership.objects.filter(
            Q(ends_at=None) | Q(ends_at__gt=when), starts_at__lte=when
        )
        if feed.team_id:
            squad = squad.filter(team_id=feed.team_id)
        if feed.role:
            squad = squad.filter(role=feed.role)
        rows = rows.filter(pk__in=squad.values("person_id"))
    if feed.kind == Kind.FIXTURE:
        if feed.competition_id:
            rows = rows.filter(Q(season__competition_id=feed.competition_id))
        if feed.team_id:
            rows = rows.filter(Q(home_id=feed.team_id) | Q(away_id=feed.team_id))
        if feed.since:
            rows = rows.filter(Q(kickoff__gte=feed.since))
        if feed.until:
            rows = rows.filter(Q(kickoff__lt=feed.until))
    if feed.kind == Kind.EVENT:
        rows = rows.filter(Q(retracted=False))
        if feed.team_id:
            rows = rows.filter(Q(team_id=feed.team_id))
    return rows


def detail(kind: Kind, pk: UUID) -> Entity | None:
    return _rows(Feed(kind), timezone.now()).filter(pk=pk).first()


def resolve_alias(feed: Feed) -> Entity | None:
    if feed.alias is None:
        raise InvalidPage("invalid_filter")
    matches = list(_rows(feed, timezone.now())[:2])
    if len(matches) > 1:
        raise Conflict("ambiguous_alias")
    return matches[0] if matches else None


def page(feed: Feed, *, viewer: UUID, size: int = 25, cursor: str | None = None) -> Page:
    if type(size) is not int or not 1 <= size <= 100:
        raise InvalidPage("invalid_page_size")
    scope = hashlib.sha256(f"{viewer}:{feed}:{size}:created".encode()).hexdigest()
    now = at = timezone.now()
    boundary = Q()
    if cursor is not None:
        try:
            binding, start, previous, pk = signing.loads(cursor, salt=SALT, max_age=TTL)
            at = datetime.fromisoformat(start)
            stamp = datetime.fromisoformat(previous)
            if binding != scope or not now - TTL < at <= now:
                raise InvalidPage("invalid_cursor")
            boundary = Q(created_at__lt=stamp) | Q(created_at=stamp, pk__lt=UUID(pk))
        except (signing.BadSignature, ValueError, TypeError) as exc:
            raise InvalidPage("invalid_cursor") from exc
    rows = list(_rows(feed, at).filter(boundary).order_by("-created_at", "-pk")[: size + 1])
    following = None
    if len(rows) > size:
        rows.pop()
        last = rows[-1]
        following = signing.dumps(
            [scope, at.isoformat(), last.created_at.isoformat(), str(last.pk)], salt=SALT
        )
    return Page(rows, following)


def linked(
    entity_id: UUID,
    feed: catalogue.Feed,
    *,
    viewer: UUID,
    size: int = 25,
    cursor: str | None = None,
) -> catalogue.Page:
    if feed.kind not in {"show", "episode"}:
        raise InvalidPage("invalid_filter")
    links = ContentFootballLink.objects.filter(entity_id=entity_id).exclude(
        entity__as_matchevent__retracted=True
    )
    selection = catalogue.Selection(f"football:{entity_id}", links.values(feed.kind + "_id"))
    return catalogue.page(feed, viewer=viewer, size=size, cursor=cursor, selection=selection)
