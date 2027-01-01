"""Follows, explicit pins, inbox decisions and bookmarks never start playback."""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.models import Episode
from domains.content.selectors import public_episodes, public_shows
from domains.football.models import Kind
from domains.football.selectors import detail
from domains.playback.authority import identifier, integer

from .commands import Change, Command
from .models import Attention, Bookmark, DownloadIntent, DownloadPolicy, Follow, InboxItem, Queue
from .ordering import visible


def checked_episode(pk: UUID) -> Episode:
    identifier(pk)
    item = public_episodes(timezone.now()).filter(pk=pk).first()
    if not item:
        raise PermissionDenied
    return item


def refresh(owner: Queue, show: UUID, newest: int, *, inbox: bool = True) -> bool:
    """Reconcile this show's automatic reasons, retaining independent manual pins."""
    latest = list(
        public_episodes(timezone.now())
        .filter(show_id=show)
        .order_by("-published_at", "-pk")
        .values_list("pk", flat=True)[:100]
    )
    changed = False
    if inbox:
        known = set(
            InboxItem.objects.filter(owner=owner, episode_id__in=latest).values_list(
                "episode_id", flat=True
            )
        )
        additions = [InboxItem(owner=owner, episode_id=k) for k in latest if k not in known]
        if owner.guest and len(additions) + InboxItem.objects.filter(owner=owner).count() > 2000:
            raise Conflict("collection_full")
        InboxItem.objects.bulk_create(additions)
        changed = bool(additions)
    desired = latest[:newest]
    items = DownloadIntent.objects.filter(owner=owner, episode__show_id=show)
    stale = items.filter(automatic=True).exclude(episode_id__in=desired)
    deleted, _ = stale.filter(pinned=False).delete()
    reset = stale.filter(pinned=True).update(automatic=False)
    selected = items.filter(episode_id__in=desired)
    updated = selected.filter(automatic=False).update(automatic=True)
    missing = set(desired) - set(selected.values_list("episode_id", flat=True))
    DownloadIntent.objects.bulk_create(
        [DownloadIntent(owner=owner, episode_id=k, automatic=True) for k in missing]
    )
    return changed or bool(deleted or reset or updated or missing)


@dataclass(frozen=True)
class FollowShow(Command):
    show: UUID
    following: bool
    newest: int = 0

    def apply(self, owner: Queue) -> Change:
        identifier(self.show)
        integer(self.newest, 0, 20)
        if type(self.following) is not bool or (not self.following and self.newest):
            raise ValidationError("Invalid follow.")
        rows = Follow.objects.filter(owner=owner, show_id=self.show)
        if not self.following:
            deleted, _ = rows.delete()
            if deleted:
                refresh(owner, self.show, 0, inbox=False)
            return Change(bool(deleted))
        if not public_shows(timezone.now()).filter(pk=self.show).exists():
            raise PermissionDenied
        row = rows.first()
        changed = not row or row.newest != self.newest
        if changed:
            if owner.guest and not row and Follow.objects.filter(owner=owner).count() >= 20:
                raise Conflict("collection_full")
            Follow.objects.update_or_create(
                owner=owner, show_id=self.show, defaults={"newest": self.newest}
            )
        return Change(refresh(owner, self.show, self.newest) or changed)


@dataclass(frozen=True)
class FollowEntity(Command):
    entity: UUID
    kind: str
    following: bool

    def apply(self, owner: Queue) -> Change:
        identifier(self.entity)
        if (
            self.kind not in (Kind.TEAM, Kind.COMPETITION, Kind.PERSON)
            or type(self.following) is not bool
        ):
            raise ValidationError("Invalid football subject.")
        if not detail(Kind(self.kind), self.entity):
            raise PermissionDenied
        rows = Follow.objects.filter(owner=owner, entity_id=self.entity)
        if self.following:
            if (
                owner.guest
                and not rows.exists()
                and Follow.objects.filter(owner=owner).count() >= 20
            ):
                raise Conflict("collection_full")
            _, created = Follow.objects.get_or_create(owner=owner, entity_id=self.entity)
            return Change(created)
        return Change(bool(rows.delete()[0]))


@dataclass(frozen=True)
class SaveBookmark(Command):
    episode: UUID
    position_ms: int
    note: str = ""

    def apply(self, owner: Queue) -> Change:
        item = checked_episode(self.episode)
        if not item.duration_ms:
            raise Conflict("invalid_transition")
        integer(self.position_ms, 0, item.duration_ms)
        if not isinstance(self.note, str) or len(self.note) > 500 or "\x00" in self.note:
            raise ValidationError("Invalid note.")
        if owner.guest and Bookmark.objects.filter(owner=owner).count() >= 100:
            raise Conflict("collection_full")
        row = Bookmark.objects.create(
            owner=owner, episode=item, position_ms=self.position_ms, note=self.note
        )
        return Change(True, row.pk)


@dataclass(frozen=True)
class DeleteBookmark(Command):
    bookmark: UUID

    def apply(self, owner: Queue) -> Change:
        identifier(self.bookmark)
        if not Bookmark.objects.filter(owner=owner, pk=self.bookmark).delete()[0]:
            raise PermissionDenied
        return Change(True)


@dataclass(frozen=True)
class MarkInbox(Command):
    episodes: tuple[UUID, ...]
    state: str

    def apply(self, owner: Queue) -> Change:
        if self.state not in Attention.values or not 1 <= len(self.episodes) <= 100:
            raise ValidationError("Invalid inbox decision.")
        for key in self.episodes:
            identifier(key)
        ids = list(set(self.episodes))
        rows = InboxItem.objects.filter(owner=owner, episode_id__in=ids)
        if rows.count() != len(ids):
            raise PermissionDenied
        visible(ids)
        return Change(bool(rows.exclude(state=self.state).update(state=self.state)))


@dataclass(frozen=True)
class Pin(Command):
    episode: UUID
    pinned: bool

    def apply(self, owner: Queue) -> Change:
        identifier(self.episode)
        if type(self.pinned) is not bool:
            raise ValidationError("Invalid pin.")
        row = DownloadIntent.objects.filter(owner=owner, episode_id=self.episode).first()
        if self.pinned:
            checked_episode(self.episode)
        if not row and self.pinned:
            if (
                owner.guest
                and DownloadIntent.objects.filter(owner=owner, pinned=True).count() >= 100
            ):
                raise Conflict("collection_full")
            DownloadIntent.objects.create(owner=owner, episode_id=self.episode, pinned=True)
        elif not row or row.pinned == self.pinned:
            return Change(False)
        elif not self.pinned and not row.automatic:
            row.delete()
        else:
            row.pinned = self.pinned
            row.save(update_fields=["pinned"])
        return Change(True)


@dataclass(frozen=True)
class Preferences(Command):
    wifi_only: bool
    data_saver: bool
    storage_mb: int

    def apply(self, owner: Queue) -> Change:
        if type(self.wifi_only) is not bool or type(self.data_saver) is not bool:
            raise ValidationError("Invalid policy.")
        integer(self.storage_mb, 32, 65536)
        values = dict(
            wifi_only=self.wifi_only, data_saver=self.data_saver, storage_mb=self.storage_mb
        )
        if DownloadPolicy.objects.filter(owner=owner, **values).exists():
            return Change(False)
        DownloadPolicy.objects.update_or_create(owner=owner, defaults=values)
        return Change(True)
