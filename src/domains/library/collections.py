"""Private folders, manual playlists and finite smart playlist rules."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import QuerySet
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.models import Episode
from domains.content.selectors import public_episodes, public_shows
from domains.playback.authority import identifier, integer
from domains.playback.models import ListenerHistory, PlaybackProgress

from .commands import Change, Command
from .models import Bookmark, Folder, Follow, Kind, Playlist, Queue
from .ordering import manual, ordered, playlist_for, store, visible

FLAGS = {"followed", "bookmarked", "played", "completed"}


def validate_rules(rules: dict) -> None:
    if (
        not isinstance(rules, dict)
        or not rules
        or rules.keys() - FLAGS - {"within_days", "max_duration_ms", "show", "sort"}
        or rules.get("sort", "newest") not in ("newest", "oldest")
    ):
        raise ValidationError("Invalid smart query.")
    for field in FLAGS & rules.keys():
        if type(rules[field]) is not bool:
            raise ValidationError("Expected boolean filter.")
    if "within_days" in rules:
        integer(rules["within_days"], 1, 365)
    if "max_duration_ms" in rules:
        integer(rules["max_duration_ms"], 1)
    if "show" in rules:
        show = rules["show"]
        try:
            if not isinstance(show, str) or str(UUID(show)) != show:
                raise ValueError
        except ValueError:
            raise ValidationError("Invalid show.") from None
        if not public_shows(timezone.now()).filter(pk=show).exists():
            raise PermissionDenied


def matches(
    owner: Queue, rules: dict, at: datetime, history: ListenerHistory | None
) -> QuerySet[Episode]:
    """Only fixed, conjunctive predicates. No client-supplied lookups or expressions."""
    validate_rules(rules)
    rows = public_episodes(at)
    if "show" in rules:
        rows = rows.filter(show_id=rules["show"])
    if "within_days" in rules:
        rows = rows.filter(published_at__gte=at - timedelta(days=rules["within_days"]))
    if "max_duration_ms" in rules:
        rows = rows.filter(duration_ms__lte=rules["max_duration_ms"])
    if "followed" in rules:
        shows = Follow.objects.filter(owner=owner, show__isnull=False).values("show_id")
        rows = (
            rows.filter(show_id__in=shows) if rules["followed"] else rows.exclude(show_id__in=shows)
        )
    if "bookmarked" in rules:
        saved = Bookmark.objects.filter(owner=owner).values("episode_id")
        rows = rows.filter(pk__in=saved) if rules["bookmarked"] else rows.exclude(pk__in=saved)
    for field in ("played", "completed"):
        if field in rules:
            progress = PlaybackProgress.objects.filter(history=history, programme=None)
            if field == "completed":
                progress = progress.filter(completed_at__isnull=False)
            ids = progress.values("episode_id")
            rows = rows.filter(pk__in=ids) if rules[field] else rows.exclude(pk__in=ids)
    return rows


def label(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 120 or "\x00" in value:
        raise ValidationError("Invalid name.")
    return value.strip()


def folder_for(owner: Queue, key: UUID) -> Folder:
    identifier(key)
    row = Folder.objects.filter(owner=owner, pk=key).first()
    if not row:
        raise PermissionDenied
    return row


@dataclass(frozen=True)
class CreateFolder(Command):
    name: str

    def apply(self, owner: Queue) -> Change:
        if owner.guest and Folder.objects.filter(owner=owner).count() >= 20:
            raise Conflict("collection_full")
        row = Folder.objects.create(owner=owner, name=label(self.name))
        return Change(True, row.pk)


@dataclass(frozen=True)
class CreatePlaylist(Command):
    name: str
    kind: str
    folder: UUID | None = None
    rules: dict | None = None

    def apply(self, owner: Queue) -> Change:
        if self.kind not in Kind.values or (self.kind == Kind.SMART) != (self.rules is not None):
            raise ValidationError("Playlist kind and rules disagree.")
        if self.rules is not None:
            validate_rules(self.rules)
        if owner.guest and Playlist.objects.filter(owner=owner).count() >= 20:
            raise Conflict("collection_full")
        folder = folder_for(owner, self.folder) if self.folder is not None else None
        row = Playlist.objects.create(
            owner=owner, folder=folder, name=label(self.name), kind=self.kind, rules=self.rules
        )
        return Change(True, row.pk)


@dataclass(frozen=True)
class FilePlaylist(Command):
    playlist: UUID
    folder: UUID | None

    def apply(self, owner: Queue) -> Change:
        row = playlist_for(owner, self.playlist)
        folder = folder_for(owner, self.folder) if self.folder is not None else None
        if row.folder_id == self.folder:
            return Change(False)
        row.folder = folder
        row.save(update_fields=["folder"])
        return Change(True)


@dataclass(frozen=True)
class ReviseRules(Command):
    playlist: UUID
    rules: dict

    def apply(self, owner: Queue) -> Change:
        row = playlist_for(owner, self.playlist)
        if row.kind != Kind.SMART:
            raise Conflict("invalid_transition")
        validate_rules(self.rules)
        if row.rules == self.rules:
            return Change(False)
        row.rules = self.rules
        row.save(update_fields=["rules"])
        return Change(True)


@dataclass(frozen=True)
class Transfer(Command):
    source_playlist: UUID
    target_playlist: UUID
    episode: UUID
    position: int

    def apply(self, owner: Queue) -> Change:
        source = manual(owner, self.source_playlist)
        target = manual(owner, self.target_playlist)
        identifier(self.episode)
        left, right = ordered(source), ordered(target)
        if source == target or self.episode not in left or self.episode in right:
            raise Conflict("invalid_transition")
        integer(self.position, 0, len(right))
        visible([self.episode])
        left.remove(self.episode)
        right.insert(self.position, self.episode)
        store(source, left)
        store(target, right)
        return Change(True)


@dataclass(frozen=True)
class DeleteCollection(Command):
    collection: str
    target: UUID

    def apply(self, owner: Queue) -> Change:
        if self.collection == "folder":
            folder_for(owner, self.target).delete()
        elif self.collection == "playlist":
            playlist_for(owner, self.target).delete()
        else:
            raise ValidationError("Unknown collection.")
        return Change(True)
