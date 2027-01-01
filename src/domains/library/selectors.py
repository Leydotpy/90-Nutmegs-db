"""Private, revision-bound keyset pages. No capability URLs or authority decisions."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Case, F, Q, QuerySet, When
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.selectors import public_episodes, public_shows
from domains.playback.authority import Player, readable

from .collections import folder_for, matches
from .commands import etag, owner_for
from .models import (
    Attention,
    Bookmark,
    DownloadIntent,
    DownloadPolicy,
    Folder,
    Follow,
    InboxItem,
    Kind,
    Playlist,
    PlaylistItem,
    QueueItem,
)
from .ordering import playlist_for

COLLECTIONS = (
    "queue",
    "folders",
    "playlists",
    "items",
    "follows",
    "bookmarks",
    "inbox",
    "downloads",
)
SALT = "library.page.v1"


@dataclass(frozen=True)
class Page:
    results: list[dict]
    next_cursor: str | None
    validator: str


def _window(cursor: str | None, scope: list, revision: list, field: str) -> tuple[datetime, Q]:
    if cursor is None:
        return timezone.now(), Q()
    try:
        if not isinstance(cursor, str) or len(cursor) > 768:
            raise ValueError
        subject, versions, timestamp, anchor, key = signing.loads(cursor, salt=SALT, max_age=900)
        if subject != scope:
            raise ValueError
        if versions != revision:
            raise Conflict("collection_changed")
        at = datetime.fromisoformat(timestamp)
        order = field.lstrip("-")
        value = int(anchor) if order == "position" else datetime.fromisoformat(anchor)
        op = "lt" if field.startswith("-") else "gt"
        after = Q(**{f"{order}__{op}": value}) | Q(**{order: value, f"pk__{op}": UUID(key)})
        return at, after
    except ValueError, TypeError, signing.BadSignature:
        raise ValidationError("invalid_cursor") from None


@transaction.atomic
def page(
    player: Player,
    collection: str,
    *,
    resource: UUID | None = None,
    playlist: UUID | None = None,
    folder: UUID | None = None,
    state: str | None = None,
    cursor: str | None = None,
    size: int = 25,
) -> Page:
    if type(size) is not int or not 1 <= size <= 100:
        raise ValidationError("invalid_page_size")
    if (
        collection not in COLLECTIONS
        or (resource is not None and collection not in ("folders", "playlists", "bookmarks"))
        or (collection == "items") != (playlist is not None)
        or (folder is not None and collection != "playlists")
        or (state is not None and (collection != "inbox" or state not in Attention.values))
    ):
        raise ValidationError("Invalid filter.")
    owner = owner_for(player)
    if folder is not None:
        folder_for(owner, folder)
    target = playlist_for(owner, playlist) if playlist is not None else None
    scope = [str(owner.pk), collection, str(resource), str(playlist), str(folder), state]
    field = "-created_at"
    history = None
    rules = None
    if target and target.kind == Kind.SMART:
        rules = target.rules
        if not isinstance(rules, dict):
            raise ValidationError("Invalid smart query.")
        if "played" in rules or "completed" in rules:
            history = readable(player)
        field = "published_at" if rules.get("sort") == "oldest" else "-published_at"
    elif collection in ("queue", "items"):
        field = "position"
    revisions = [owner.version, history.revision if history else None]
    at, after = _window(cursor, scope, revisions, field)
    episodes = public_episodes(at).values("id")
    rows: QuerySet[Any]
    fields: tuple[str, ...]
    if rules is not None:
        rows = matches(owner, rules, at, history).annotate(episode_id=F("id"))
        fields = ("episode_id",)
    elif collection in ("queue", "items"):
        rows = (
            PlaylistItem.objects.filter(playlist=target)
            if target
            else QueueItem.objects.filter(owner=owner)
        )
        rows = rows.annotate(visible_id=Case(When(episode_id__in=episodes, then=F("episode_id"))))
        fields = ("visible_id", "position")
    elif collection == "folders":
        rows = Folder.objects.filter(owner=owner)
        fields = ("id", "name")
    elif collection == "playlists":
        rows = Playlist.objects.filter(owner=owner)
        if folder is not None:
            rows = rows.filter(folder_id=folder)
        fields = ("id", "name", "folder_id", "kind", "rules")
    elif collection == "follows":
        rows = (
            Follow.objects.filter(owner=owner)
            .filter(Q(entity__isnull=False) | Q(show_id__in=public_shows(at).values("id")))
            .annotate(entity_kind=F("entity__kind"))
        )
        fields = ("show_id", "entity_id", "entity_kind", "newest")
    elif collection == "bookmarks":
        rows = Bookmark.objects.filter(owner=owner, episode_id__in=episodes)
        fields = ("id", "episode_id", "position_ms", "note")
    elif collection == "inbox":
        rows = InboxItem.objects.filter(
            owner=owner, episode_id__in=episodes, state=state or Attention.NEW
        )
        fields = ("episode_id", "state")
    else:
        rows = DownloadIntent.objects.filter(owner=owner, episode_id__in=episodes)
        fields = ("episode_id", "pinned", "automatic")

    if resource is not None:
        rows = rows.filter(pk=resource)
    order = field.lstrip("-")
    tie = "-pk" if field.startswith("-") else "pk"
    data = list(
        rows.filter(after)
        .order_by(field, tie)
        .values(*dict.fromkeys((*fields, order, "pk")))[: size + 1]
    )
    if resource is not None and not data:
        raise PermissionDenied
    next_cursor = None
    if len(data) > size:
        last = data[size - 1]
        anchor = last[order]
        next_cursor = signing.dumps(
            [
                scope,
                revisions,
                at.isoformat(),
                anchor if isinstance(anchor, int) else anchor.isoformat(),
                str(last["pk"]),
            ],
            salt=SALT,
        )
    results = [
        {("episode_id" if key == "visible_id" else key): row[key] for key in fields}
        for row in data[:size]
    ]
    return Page(results, next_cursor, etag(owner))


@transaction.atomic
def policy(player: Player) -> tuple[dict, str]:
    owner = owner_for(player)
    row = DownloadPolicy.objects.filter(owner=owner).first() or DownloadPolicy(owner=owner)
    return {
        "wifi_only": row.wifi_only,
        "data_saver": row.data_saver,
        "storage_mb": row.storage_mb,
    }, etag(owner)
