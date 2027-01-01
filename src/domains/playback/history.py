"""Owner-only resume pages and the playback part of a verified guest handoff."""

from datetime import datetime
from uuid import UUID, uuid4

from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from domains.commerce.policy import Listener
from domains.content.commands import Conflict

from .authority import Guest, Player, Timeline, authorize, history, integer, readable
from .models import ListenerHistory, PlaybackDevice, PlaybackProgress
from .sessions import changed

SALT = "playback.continue.v1"


@transaction.atomic
def continuing(player: Player, *, cursor: str | None = None, limit: int = 5) -> dict:
    integer(limit, 1, 10)
    owner = readable(player)
    if not owner:
        if cursor is not None:
            raise ValidationError("invalid_cursor")
        return {"results": [], "next_cursor": None}
    rows = PlaybackProgress.objects.filter(
        history=owner,
        programme=None,
        completed_at=None,
        position_ms__gt=0,
    ).select_related("episode__show")
    if cursor is not None:
        try:
            if not isinstance(cursor, str) or len(cursor) > 512:
                raise ValueError
            subject, revision, when, key = signing.loads(cursor, salt=SALT, max_age=900)
            if subject != str(owner.pk):
                raise ValueError
            if revision != owner.revision:
                raise Conflict("collection_changed")
            played = datetime.fromisoformat(when)
            rows = rows.filter(
                Q(last_played_at__lt=played) | Q(last_played_at=played, pk__lt=UUID(key))
            )
        except ValueError, TypeError, signing.BadSignature:
            raise ValidationError("invalid_cursor") from None
    # Bound work even if every candidate has been withdrawn or lost its entitlement.
    page = list(rows.order_by("-last_played_at", "-pk")[: limit + 1])
    results = []
    for row in page[:limit]:
        try:
            if authorize(player, row.episode, None) != Timeline.saved(row):
                continue
        except PermissionDenied:
            continue
        results.append(
            {
                "episode": row.episode_id,
                "position_ms": row.position_ms,
                "duration_ms": row.duration_ms,
                "last_played_at": row.last_played_at,
            }
        )
    next_cursor = None
    if len(page) > limit:
        last = page[limit - 1]
        next_cursor = signing.dumps(
            [str(owner.pk), owner.revision, last.last_played_at.isoformat(), str(last.pk)],
            salt=SALT,
        )
    return {"results": results, "next_cursor": next_cursor}


@transaction.atomic
def merge(listener: Listener, guest: Guest) -> int:
    """Called by the verified handoff owner. Account history always wins per episode."""
    if not isinstance(listener, Listener) or not isinstance(guest, Guest):
        raise PermissionDenied
    owner = history(listener)
    proof = guest.current(listener.subject)
    source, _ = ListenerHistory.objects.select_for_update().get_or_create(
        guest=proof.guest, defaults={"expires_at": proof.expires}
    )
    if source.expires_at != proof.expires or proof.expires <= timezone.now():
        raise PermissionDenied
    if source.merged_into_id:
        if source.merged_into_id != owner.pk:
            raise PermissionDenied
        return 0
    existing = PlaybackProgress.objects.filter(history=owner, programme=None).values("episode_id")
    incoming = list(
        PlaybackProgress.objects.filter(history=source, programme=None).exclude(
            episode_id__in=existing
        )
    )
    for row in incoming:
        row.history = owner
        row.id = uuid4()
    PlaybackProgress.objects.bulk_create(incoming)
    # Never transfer active sessions, device bindings or idempotency keys.
    PlaybackDevice.objects.filter(history=source).delete()
    PlaybackProgress.objects.filter(history=source).delete()
    source.merged_into = owner
    source.save(update_fields=["merged_into"])
    if incoming:
        changed(owner)
    return len(incoming)


@transaction.atomic
def purge_expired(*, limit: int = 50) -> int:
    integer(limit, 1, 100)
    due = list(
        ListenerHistory.objects.select_for_update(skip_locked=True)
        .filter(guest__isnull=False, expires_at__lte=timezone.now())
        .order_by("expires_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
    ListenerHistory.objects.filter(pk__in=due).delete()
    return len(due)
