from collections.abc import Callable
from datetime import datetime, timedelta
from hashlib import sha256
from random import SystemRandom
from typing import Any
from uuid import UUID, uuid4

from asgiref.sync import sync_to_async
from django.db import close_old_connections, connection, transaction
from django.db.models import Q
from django.utils import timezone

from domains.events.models import EventRecord, OperatorAudit, QuarantinedMessage, StreamPosition
from integrations.event_routes import EventRoute
from integrations.validation import ContractError
from nutmegs.contracts.v1 import services_pb2 as w

OUTBOX = "outbox"
MAX_ATTEMPTS = 5
LEASE = timedelta(seconds=30)
REPLAY_HORIZON = timedelta(days=7)
jitter = SystemRandom()


def outside_transaction() -> None:
    if connection.in_atomic_block or not connection.get_autocommit():
        raise transaction.TransactionManagementError(
            "Event delivery requires a committed transaction boundary"
        )


@sync_to_async
def database_call[T, **P](work: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    # A long-running subscriber has no Django HTTP request boundary to release DB connections.
    outside_transaction()
    close_old_connections()
    try:
        return work(*args, **kwargs)
    finally:
        close_old_connections()


def scope(mailbox: str, event: w.Event) -> dict[str, Any]:
    if event.aggregate_version >= 2**63:
        raise ContractError(w.BAD_INPUT)
    return dict(
        mailbox=mailbox,
        producer=event.producer,
        tenant_id=UUID(event.tenant_id) if event.HasField("tenant_id") else None,
        aggregate_type=event.aggregate_type,
        aggregate_id=UUID(event.aggregate_id),
    )


def position(key: dict[str, Any]) -> StreamPosition:
    row, _ = StreamPosition.objects.select_for_update().get_or_create(**key)
    return row


def stored_event(
    mailbox: str,
    event: w.Event,
    frame: bytes,
    route: EventRoute,
    *,
    admitted_frame: bytes | None = None,
) -> tuple[EventRecord, bool]:
    key = scope(mailbox, event)
    digest = sha256(frame).hexdigest()
    row, created = EventRecord.objects.get_or_create(
        mailbox=mailbox,
        event_id=UUID(event.event_id),
        defaults={
            **key,
            "audience": route.audience,
            "event_type": event.type,
            "schema_version": event.schema_version,
            "sequence": event.aggregate_version,
            "digest": digest,
            "frame": frame if admitted_frame is None else admitted_frame,
        },
    )
    if row.digest != digest or row.audience != route.audience:
        raise ContractError(w.CONFLICT)
    return row, created


def quarantined(mailbox: str, route: EventRoute, frame: bytes, reason: str) -> None:
    QuarantinedMessage.objects.get_or_create(
        mailbox=mailbox,
        producer=route.producer,
        audience=route.audience,
        tenant_id=route.tenant,
        digest=sha256(frame).hexdigest(),
        reason=reason,
    )


def outcome(row: EventRecord, state: str, reason: str, now: datetime) -> None:
    row.state = state
    row.reason = reason
    row.lease_token = row.lease_until = None
    row.settled_at = now if state in (EventRecord.State.DEAD, EventRecord.State.DONE) else None
    if state == EventRecord.State.PENDING:
        # Full jitter with a small minimum to prevent a hot retry loop.
        row.available_at = now + timedelta(
            seconds=jitter.uniform(0.25, min(60, 2 ** min(row.attempts, 6)))
        )
    row.save(
        update_fields=(
            "state",
            "reason",
            "lease_token",
            "lease_until",
            "settled_at",
            "available_at",
            "attempts",
        )
    )


def claimable(now: datetime) -> Q:
    return Q(state="pending", available_at__lte=now) | Q(state="leased", lease_until__lte=now)


def take_lease(row: EventRecord, now: datetime) -> UUID | None:
    """Persist each attempt before delivery, including attempts that end in a process crash."""
    if row.attempts >= MAX_ATTEMPTS:
        outcome(row, "dead", "RETRY_EXHAUSTED", now)
        return None
    row.state = "leased"
    row.lease_token, row.lease_until = uuid4(), now + LEASE
    row.attempts += 1
    row.save(update_fields=("state", "lease_token", "lease_until", "attempts"))
    return row.lease_token


def failed(row: EventRecord, reason: str, *, retryable: bool, now: datetime) -> None:
    retry = retryable and row.attempts < MAX_ATTEMPTS
    outcome(row, EventRecord.State.PENDING if retry else EventRecord.State.DEAD, reason, now)


def prune(limit: int = 500) -> dict[str, int]:
    """Bound each cleanup transaction. Keep stream high-water marks and unresolved gaps."""
    if not 1 <= limit <= 2000:
        raise ValueError("Invalid retention batch size")
    now = timezone.now()
    cutoff = now - REPLAY_HORIZON
    with transaction.atomic():
        done = list(
            EventRecord.objects.select_for_update(skip_locked=True)
            .filter(state="done", settled_at__lt=cutoff)
            .order_by("settled_at")[:limit]
            .values_list("pk", flat=True)
        )
        removed, _ = EventRecord.objects.filter(pk__in=done).delete()
        dead = list(
            EventRecord.objects.select_for_update(skip_locked=True)
            .filter(state="dead", settled_at__lt=cutoff, frame__isnull=False)
            .exclude(mailbox=OUTBOX)
            .order_by("settled_at")[:limit]
            .values_list("pk", flat=True)
        )
        redacted = EventRecord.objects.filter(pk__in=dead).update(frame=None)
        poison = list(
            QuarantinedMessage.objects.select_for_update(skip_locked=True)
            .filter(created_at__lt=now - timedelta(days=30))
            .order_by("created_at")[:limit]
            .values_list("pk", flat=True)
        )
        expired, _ = QuarantinedMessage.objects.filter(pk__in=poison).delete()
        audit = list(
            OperatorAudit.objects.select_for_update(skip_locked=True)
            .filter(created_at__lt=now - timedelta(days=365))
            .order_by("created_at")[:limit]
            .values_list("pk", flat=True)
        )
        audited, _ = OperatorAudit.objects.filter(pk__in=audit).delete()
    return {"done": removed, "redacted": redacted, "quarantine": expired, "audit": audited}
