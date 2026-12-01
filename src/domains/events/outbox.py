"""The caller appends inside its domain transaction. Dispatch runs on a separate connection."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.db import connection, transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from domains.events.models import EventRecord
from domains.events.records import (
    OUTBOX,
    claimable,
    database_call,
    failed,
    outcome,
    outside_transaction,
    position,
    scope,
    stored_event,
    take_lease,
)
from integrations.event_routes import EventRoute
from integrations.ports import EventPublisher, publish_event
from integrations.validation import RETRYABLE, ContractError, decode_event, instant, validate_event
from nutmegs.contracts.v1 import services_pb2 as w


def enqueue(event: w.Event, route: EventRoute) -> UUID:
    if not connection.in_atomic_block:
        raise transaction.TransactionManagementError(
            "Append the event inside the domain transaction"
        )
    validate_event(event, route.peer, now=timezone.now())
    reviewed = w.Event()
    reviewed.CopyFrom(event)
    reviewed.DiscardUnknownFields()
    if reviewed != event:
        # A local product writer must know which fields it is introducing into durable storage.
        raise ContractError(w.UNSUPPORTED)
    key = scope(OUTBOX, event)
    frame = event.SerializeToString(deterministic=True)
    with transaction.atomic():
        stream = position(key)
        if event.aggregate_version != stream.sequence + 1:
            existing = EventRecord.objects.filter(
                **key, event_id=event.event_id, sequence=event.aggregate_version
            ).first()
            if existing is None:
                raise ContractError(w.CONFLICT)
        record, created = stored_event(OUTBOX, event, frame, route)
        if created:
            stream.sequence = event.aggregate_version
            stream.save(update_fields=("sequence",))
        return record.pk


@dataclass(frozen=True)
class Claim:
    record_id: UUID
    token: UUID
    frame: bytes


def claim(route: EventRoute, *, now: datetime | None = None) -> Claim | None:
    outside_transaction()
    now = now or timezone.now()
    records = EventRecord.objects.filter(
        mailbox=OUTBOX, producer=route.producer, tenant_id=route.tenant
    )
    prior = records.filter(
        aggregate_type=OuterRef("aggregate_type"),
        aggregate_id=OuterRef("aggregate_id"),
        sequence__lt=OuterRef("sequence"),
    ).exclude(state="done")
    with transaction.atomic():
        row = (
            records.filter(claimable(now), ~Exists(prior), audience=route.audience)
            .select_for_update(skip_locked=True)
            .order_by("available_at", "created_at", "pk")
            .first()
        )
        if row is None:
            return None
        token = take_lease(row, now)
        return Claim(row.pk, token, row.frame_bytes()) if token else None


def settle(
    item: Claim,
    failure: w.Failure | None = None,
    *,
    expired: bool = False,
    now: datetime | None = None,
) -> bool:
    outside_transaction()
    now = now or timezone.now()
    with transaction.atomic():
        row = (
            EventRecord.objects.select_for_update()
            .filter(pk=item.record_id, state="leased", lease_token=item.token, lease_until__gt=now)
            .first()
        )
        if row is None:
            return False
        if expired:
            outcome(row, "dead", "EXPIRED", now)
        elif failure is None:
            outcome(row, "done", "", now)
        else:
            failed(
                row,
                w.Failure.Name(failure),
                retryable=failure in RETRYABLE or failure == w.DEADLINE_EXCEEDED,
                now=now,
            )
        return True


async def dispatch_one(route: EventRoute, port: EventPublisher) -> bool:
    item = await database_call(claim, route)
    if item is None:
        return False
    failure = None
    expired = False
    try:
        event = decode_event(item.frame, route.peer, audience=route.audience, now=timezone.now())
        expired = event.HasField("job_submitted") and timezone.now() >= instant(
            event.job_submitted.deadline
        )
        if not expired:
            await publish_event(port, event, route.peer)
    except ContractError as error:
        failure = error.code
    await database_call(settle, item, failure, expired=expired)
    return True
