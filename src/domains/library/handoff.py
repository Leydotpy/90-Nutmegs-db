"""One transaction for verified guest intent and the DJ-14 playback handoff."""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q

from domains.playback import history
from domains.playback.authority import Guest, Listener

from .commands import advance
from .models import (
    Bookmark,
    DownloadIntent,
    DownloadPolicy,
    Folder,
    Follow,
    InboxItem,
    Playlist,
    Queue,
    QueueItem,
    Receipt,
)
from .ordering import ordered, store


def _combine(source: Queue, target: Queue) -> None:
    account = ordered(target)
    incoming = ordered(source)
    combined = list(dict.fromkeys([*account, *incoming]))
    if account != combined:
        store(target, combined)
    QueueItem.objects.filter(owner=source).delete()
    # Keep private folder relationships, playlist IDs, item order and separate notes.
    Folder.objects.filter(owner=source).update(owner=target)
    Playlist.objects.filter(owner=source).update(owner=target)
    Bookmark.objects.filter(owner=source).update(owner=target)
    existing = Follow.objects.filter(owner=target)
    duplicate_shows = existing.filter(show__isnull=False).values("show_id")
    duplicate_entities = existing.filter(entity__isnull=False).values("entity_id")
    following = Follow.objects.filter(owner=source)
    following.filter(Q(show_id__in=duplicate_shows) | Q(entity_id__in=duplicate_entities)).delete()
    inbox = InboxItem.objects.filter(owner=source)
    inbox.filter(
        episode_id__in=InboxItem.objects.filter(owner=target).values("episode_id")
    ).delete()
    inbox.update(owner=target)
    # Account rules win. A guest pin survives even when a duplicate show rule loses.
    intents = DownloadIntent.objects.filter(owner=source)
    superseded = intents.filter(episode__show_id__in=duplicate_shows, automatic=True)
    superseded.filter(pinned=False).delete()
    superseded.filter(pinned=True).update(automatic=False)
    saved = DownloadIntent.objects.filter(owner=target)
    saved.filter(episode_id__in=intents.filter(pinned=True).values("episode_id")).update(
        pinned=True
    )
    saved.filter(episode_id__in=intents.filter(automatic=True).values("episode_id")).update(
        automatic=True
    )
    intents.filter(episode_id__in=saved.values("episode_id")).delete()
    intents.update(owner=target)
    following.update(owner=target)
    policy = DownloadPolicy.objects.filter(owner=source)
    if DownloadPolicy.objects.filter(owner=target).exists():
        policy.delete()
    else:
        policy.update(owner=target)
    Receipt.objects.filter(owner=source).delete()


@transaction.atomic
def merge(listener: Listener, guest: Guest) -> bool:
    """Only the verified server handoff calls this service, never a browser-supplied ID."""
    if not isinstance(listener, Listener) or not isinstance(guest, Guest):
        raise PermissionDenied
    listener.current("listener.library")
    proof = guest.current(listener.subject)
    account, _ = Queue.objects.get_or_create(user_id=listener.subject)
    anonymous, _ = Queue.objects.get_or_create(
        guest=proof.guest, defaults={"expires_at": proof.expires}
    )
    locked = {
        row.pk: row
        for row in Queue.objects.select_for_update()
        .filter(pk__in=[account.pk, anonymous.pk])
        .order_by("pk")
    }
    if len(locked) != 2:
        raise PermissionDenied
    target, source = locked[account.pk], locked[anonymous.pk]
    if proof != guest.current(listener.subject) or source.expires_at != proof.expires:
        raise PermissionDenied
    if source.merged_into_id:
        if source.merged_into_id != target.pk:
            raise PermissionDenied
        return False
    _combine(source, target)
    history.merge(listener, guest)
    source.merged_into = target
    advance(source)
    advance(target)
    return True
