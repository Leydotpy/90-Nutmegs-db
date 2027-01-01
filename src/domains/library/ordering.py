"""Zero-based positions. All ordering operations run under the owner's write lock."""

from dataclasses import dataclass
from random import SystemRandom
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.selectors import public_episodes
from domains.playback.authority import identifier, integer

from .commands import Change, Command
from .models import Kind, Playlist, PlaylistItem, Queue, QueueItem

MAX_ITEMS = 500
ACTIONS = ("add_last", "play_next", "play_now", "move", "remove", "clear", "replace", "shuffle")


def playlist_for(owner: Queue, pk: UUID) -> Playlist:
    identifier(pk)
    row = Playlist.objects.filter(owner=owner, pk=pk).first()
    if not row:
        raise PermissionDenied
    return row


def manual(owner: Queue, pk: UUID) -> Playlist:
    row = playlist_for(owner, pk)
    if row.kind != Kind.MANUAL:
        raise Conflict("invalid_transition")
    return row


def ordered(parent: Queue | Playlist) -> list[UUID]:
    if isinstance(parent, Playlist):
        return list(
            PlaylistItem.objects.filter(playlist=parent)
            .order_by("position")
            .values_list("episode_id", flat=True)
        )
    return list(
        QueueItem.objects.filter(owner=parent)
        .order_by("position")
        .values_list("episode_id", flat=True)
    )


def store(parent: Queue | Playlist, ids: list[UUID]) -> None:
    """Keep original insertion times and row IDs for retained items."""
    if len(ids) > MAX_ITEMS or (isinstance(parent, Queue) and parent.guest and len(ids) > 50):
        raise Conflict("collection_full")
    if isinstance(parent, Playlist):
        rows = PlaylistItem.objects.filter(playlist=parent)
        rows.exclude(episode_id__in=ids).delete()
        existing = {item.episode_id: item for item in rows}
        new = []
        for index, key in enumerate(ids):
            if key in existing:
                existing[key].position = index
            else:
                new.append(PlaylistItem(playlist=parent, episode_id=key, position=index))
        PlaylistItem.objects.bulk_update(existing.values(), ["position"], batch_size=100)
        PlaylistItem.objects.bulk_create(new)
    else:
        items = QueueItem.objects.filter(owner=parent)
        items.exclude(episode_id__in=ids).delete()
        saved = {item.episode_id: item for item in items}
        additions = []
        for index, key in enumerate(ids):
            if key in saved:
                saved[key].position = index
            else:
                additions.append(QueueItem(owner=parent, episode_id=key, position=index))
        QueueItem.objects.bulk_update(saved.values(), ["position"], batch_size=100)
        QueueItem.objects.bulk_create(additions)


def visible(ids: list[UUID]) -> None:
    if public_episodes(timezone.now()).filter(pk__in=ids).count() != len(ids):
        raise PermissionDenied


@dataclass(frozen=True)
class Order(Command):
    action: str
    episode: UUID | None = None
    position: int | None = None
    episodes: tuple[UUID, ...] | None = None
    playlist: UUID | None = None

    def apply(self, owner: Queue) -> Change:
        parent = manual(owner, self.playlist) if self.playlist is not None else owner
        if self.playlist and self.action in ("play_now", "play_next"):
            raise Conflict("invalid_transition")
        if (
            self.action not in ACTIONS
            or (self.position is not None) != (self.action == "move")
            or (self.episodes is not None) != (self.action == "replace")
            or (self.episode is None) != (self.action in ("clear", "replace", "shuffle"))
        ):
            raise ValidationError("Invalid ordering command.")
        before = ordered(parent)
        ids = before.copy()
        if self.action == "clear":
            ids.clear()
        elif self.episodes is not None:
            if len(self.episodes) > MAX_ITEMS:
                raise ValidationError("Replacement too large.")
            for key in self.episodes:
                identifier(key)
            ids = list(dict.fromkeys(self.episodes))
            visible(ids)
        elif self.action == "shuffle":
            SystemRandom().shuffle(ids)
            if ids == before and len(ids) > 1:
                ids.reverse()
        elif self.episode is not None:
            key = self.episode
            identifier(key)
            if self.action in ("remove", "move") and key not in ids:
                raise Conflict("invalid_transition")
            if self.action in ("play_now", "play_next", "add_last"):
                visible([key])
            if self.action == "add_last" and key in ids:
                return Change(False)
            if key in ids:
                ids.remove(key)
            if self.action == "move" and self.position is not None:
                integer(self.position, 0, len(ids))
                ids.insert(self.position, key)
            elif self.action == "play_now":
                ids.insert(0, key)
            elif self.action == "play_next":
                ids.insert(1, key)
            elif self.action == "add_last":
                ids.append(key)
        if ids != before:
            store(parent, ids)
        return Change(ids != before)
