"""A single write lock, version and retry boundary for each private library."""

import json
from dataclasses import asdict, dataclass
from datetime import timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from domains.content.commands import Conflict
from domains.playback.authority import Guest, Listener, Player, identifier, integer

from .models import Queue, Receipt


def owner_for(player: Player) -> Queue:
    """Call inside atomic. Lock the live subject or verified binding before its queue."""
    viewer = player.viewer
    rows = Queue.objects.select_for_update()
    if isinstance(viewer, Listener):
        viewer.current("listener.library")
        return rows.get_or_create(user_id=viewer.subject)[0]
    if not isinstance(viewer, Guest):
        raise PermissionDenied
    proof = viewer.current()
    owner, _ = rows.get_or_create(guest=proof.guest, defaults={"expires_at": proof.expires})
    if (
        owner.merged_into_id
        or owner.expires_at != proof.expires
        or viewer.current() != proof
    ):
        raise PermissionDenied
    return owner


def etag(owner: Queue) -> str:
    return f'"{owner.pk}.{owner.version}"'


def advance(owner: Queue) -> None:
    owner.version += 1
    owner.save(update_fields=["version", "updated_at", "merged_into"])


@dataclass(frozen=True)
class Change:
    changed: bool
    resource: UUID | None = None


@dataclass(frozen=True)
class Command:
    def apply(self, owner: Queue) -> Change:
        raise NotImplementedError


@dataclass(frozen=True)
class Result:
    version: int
    resource: UUID | None
    validator: str


@transaction.atomic
def execute(player: Player, command: Command, *, expected: str | None, key: UUID) -> Result:
    owner = owner_for(player)
    identifier(key)
    if expected is None:
        raise Conflict("precondition_required")
    if not isinstance(expected, str) or len(expected) > 80:
        raise Conflict("stale_version")
    operation = type(command).__name__
    try:
        payload = json.dumps([expected, asdict(command)], sort_keys=True, default=str)
    except (RecursionError, ValueError, TypeError):
        raise ValidationError("Malformed command.") from None
    if len(payload) > 32768:
        raise ValidationError("Command too large.")
    digest = salted_hmac("library.retry.v1", payload, algorithm="sha256").hexdigest()
    now = timezone.now()
    previous = Receipt.objects.filter(owner=owner, operation=operation, key=key).first()
    if previous and previous.expires_at > now:
        if previous.digest != digest:
            raise Conflict("idempotency_conflict")
        return Result(previous.version, previous.resource, etag(owner))
    if expected != etag(owner):
        raise Conflict("stale_version")
    if previous:
        previous.delete()
    result = command.apply(owner)
    if result.changed:
        advance(owner)
    Receipt.objects.create(
        owner=owner,
        key=key,
        operation=operation,
        digest=digest,
        version=owner.version,
        resource=result.resource,
        expires_at=now + timedelta(days=1),
    )
    return Result(owner.version, result.resource, etag(owner))


@transaction.atomic
def purge_expired(*, limit: int = 50) -> tuple[int, int]:
    integer(limit, 1, 100)
    now = timezone.now()
    guests = list(
        Queue.objects.select_for_update(skip_locked=True)
        .filter(guest__isnull=False, expires_at__lte=now)
        .order_by("expires_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
    Queue.objects.filter(pk__in=guests).delete()
    retries = list(
        Receipt.objects.select_for_update(skip_locked=True)
        .filter(expires_at__lte=now)
        .order_by("expires_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
    Receipt.objects.filter(pk__in=retries).delete()
    return len(guests), len(retries)
