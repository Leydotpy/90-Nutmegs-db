"""Live public metadata only. No selector grants playback or commercial access."""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from django.core import signing
from django.db.models import Q, QuerySet
from django.utils import timezone

from .models import Episode, Ownership, Season, Show, State, Visibility

type Kind = Literal["show", "season", "episode"]
type Item = Show | Season | Episode

CURSOR_TTL = timedelta(minutes=15)
SALT = "content.publications.v1"


class InvalidPage(ValueError):
    pass


@dataclass(frozen=True)
class Feed:
    kind: Kind
    show_id: UUID | None = None
    season_id: UUID | None = None

    def __post_init__(self) -> None:
        if (
            self.kind not in {"show", "season", "episode"}
            or (self.kind == "show") != (self.show_id is None)
            or (self.season_id is not None and self.kind != "episode")
        ):
            raise InvalidPage("invalid_filter")


@dataclass(frozen=True)
class Page:
    results: list[Item]
    next_cursor: str | None


def _live_episodes(at: datetime) -> QuerySet[Episode]:
    return Episode.objects.filter(
        Q(season_id=None) | Q(season__status=State.PUBLISHED, season__published_at__lte=at),
        Q(show__ownership=Ownership.PLATFORM)
        | Q(show__ownership=Ownership.ORGANIZATION, show__stewardship__isnull=False),
        status=State.PUBLISHED,
        published_at__lte=at,
        show__status=State.PUBLISHED,
        show__published_at__lte=at,
    )


def released_episode(episode_id: UUID, at: datetime) -> Episode | None:
    return _live_episodes(at).select_related("show").filter(pk=episode_id).first()


def release_window(item: Episode, at: datetime) -> Literal["public", "premium", "closed"]:
    """Timing for a live catalogue entry. Commerce decides specific actions."""
    if (
        item.visibility == Visibility.PUBLIC
        and item.public_available_at
        and item.public_available_at <= at
    ):
        return "public"
    if item.premium_available_at and item.premium_available_at <= at:
        return "premium"
    return "closed"


def window(episode_id: UUID) -> Literal["public", "premium", "closed"]:
    now = timezone.now()
    item = released_episode(episode_id, now)
    return release_window(item, now) if item else "closed"


def public_shows(at: datetime) -> QuerySet[Show]:
    return Show.objects.filter(
        Q(ownership=Ownership.PLATFORM)
        | Q(ownership=Ownership.ORGANIZATION, stewardship__isnull=False),
        status=State.PUBLISHED,
        published_at__lte=at,
    ).select_related("topic")


def public_episodes(at: datetime) -> QuerySet[Episode]:
    """Composable public metadata filter for owner-scoped collections."""
    return _live_episodes(at).filter(visibility=Visibility.PUBLIC, public_available_at__lte=at)


def _visible(feed: Feed, at: datetime) -> QuerySet[Item]:
    if feed.kind == "show":
        return public_shows(at)
    if feed.show_id is None:
        raise InvalidPage("invalid_filter")
    if feed.kind == "season":
        return Season.objects.filter(
            Q(show__ownership=Ownership.PLATFORM)
            | Q(show__ownership=Ownership.ORGANIZATION, show__stewardship__isnull=False),
            status=State.PUBLISHED,
            published_at__lte=at,
            show_id=feed.show_id,
            show__status=State.PUBLISHED,
            show__published_at__lte=at,
        )
    rows = public_episodes(at).filter(show_id=feed.show_id)
    if feed.season_id:
        rows = rows.filter(season_id=feed.season_id)
    return rows.select_related("topic")


def detail(feed: Feed, identity: UUID | str) -> Item | None:
    visible = _visible(feed, timezone.now())
    if isinstance(identity, UUID):
        return visible.filter(pk=identity).first()
    return visible.filter(slug=identity).first()


@dataclass(frozen=True)
class Selection:
    """Server-owned narrowing of a public feed, with its own cursor namespace."""

    scope: str
    ids: QuerySet


def page(
    feed: Feed,
    *,
    viewer: UUID,
    size: int = 25,
    cursor: str | None = None,
    selection: Selection | None = None,
) -> Page:
    if type(size) is not int or not 1 <= size <= 100:
        raise InvalidPage("invalid_page_size")
    # Never include the viewer identifier in a readable token.
    binding_key = f"{viewer}:{feed}:{size}:newest"
    if selection is not None:
        binding_key += f":{selection.scope}"
    scope = hashlib.sha256(binding_key.encode()).hexdigest()
    now = timezone.now()
    at = now
    boundary = Q()
    if cursor is not None:
        try:
            binding, start, previous, pk = signing.loads(cursor, salt=SALT, max_age=CURSOR_TTL)
            at = datetime.fromisoformat(start)
            stamp = datetime.fromisoformat(previous)
            if binding != scope or not now - CURSOR_TTL < at <= now:
                raise InvalidPage("invalid_cursor")
            boundary = Q(published_at__lt=stamp) | Q(published_at=stamp, pk__lt=UUID(pk))
        except (signing.BadSignature, ValueError, TypeError) as exc:
            raise InvalidPage("invalid_cursor") from exc
    # Freeze the upper bound for publication and timed public availability. Always recheck
    # withdrawal and parent state. The extra row replaces an unbounded COUNT(*).
    visible = _visible(feed, at)
    if selection is not None:
        visible = visible.filter(pk__in=selection.ids)
    rows = list(visible.filter(boundary).order_by("-published_at", "-id")[: size + 1])
    following = None
    if len(rows) > size:
        rows.pop()
        last = rows[-1]
        assert last.published_at is not None
        following = signing.dumps(
            [scope, at.isoformat(), last.published_at.isoformat(), str(last.pk)], salt=SALT
        )
    return Page(rows, following)
