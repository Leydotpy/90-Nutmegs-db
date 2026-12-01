"""Commit subscriber effects and its receipt together. Untrusted bytes never reach a handler."""

from collections.abc import Callable
from hashlib import sha256
from inspect import iscoroutinefunction
from uuid import UUID

from django.db import DatabaseError, DataError, IntegrityError, transaction
from django.utils import timezone

from domains.events.models import EventRecord
from domains.events.records import (
    claimable,
    database_call,
    failed,
    outcome,
    outside_transaction,
    position,
    quarantined,
    scope,
    stored_event,
    take_lease,
)
from integrations.event_routes import EventRoute, subscriber_name
from integrations.ports import EventConsumer
from integrations.validation import RETRYABLE, ContractError, MachinePeer, decode_event, instant
from nutmegs.contracts.v1 import services_pb2 as w

type Handler = Callable[[w.Event], None]


def stage(subscription: str, route: EventRoute, frame: bytes, peer: MachinePeer) -> UUID | None:
    mailbox = "inbox." + subscriber_name(subscription)
    now = timezone.now()
    try:
        if peer.service != route.producer or peer.audience != route.audience:
            raise ContractError(w.DENIED)
        event = decode_event(frame, peer, audience=route.audience, now=now)
        key = scope(mailbox, event)
        if key["tenant_id"] != route.tenant:
            raise ContractError(w.DENIED)
        event.DiscardUnknownFields()
        with transaction.atomic():
            stream = position(key)
            existing = EventRecord.objects.filter(**key, sequence=event.aggregate_version).first()
            if existing and (
                str(existing.event_id) != event.event_id
                or existing.digest != sha256(frame).hexdigest()
            ):
                raise ContractError(w.CONFLICT)
            if existing is None and event.aggregate_version <= stream.sequence:
                raise ContractError(w.CONFLICT)
            row, _ = stored_event(
                mailbox,
                event,
                frame,
                route,
                admitted_frame=event.SerializeToString(deterministic=True),
            )
            return row.pk
    except ContractError as exc:
        quarantined(mailbox, route, frame, w.Failure.Name(exc.code))
        return None


def apply_record(record_id: UUID, subscription: str, route: EventRoute, handler: Handler) -> str:
    mailbox = "inbox." + subscriber_name(subscription)
    outside_transaction()
    if iscoroutinefunction(handler) or iscoroutinefunction(getattr(handler, "__call__", None)):
        raise TypeError("An event handler must be a synchronous database operation")
    records = EventRecord.objects.filter(
        pk=record_id,
        mailbox=mailbox,
        producer=route.producer,
        audience=route.audience,
        tenant_id=route.tenant,
    )
    with transaction.atomic():
        row = records.select_for_update().get()
        now = timezone.now()
        if (
            row.state in ("done", "dead")
            or row.available_at > now
            or (row.lease_until and row.lease_until > now)
        ):
            return row.state
        token = take_lease(row, now)
        if token is None:
            return row.state

    with transaction.atomic():
        row = records.select_for_update().get()
        now = timezone.now()
        if row.lease_token != token or row.lease_until is None or row.lease_until <= now:
            return row.state
        try:
            event = decode_event(row.frame_bytes(), route.peer, audience=route.audience, now=now)
            stream = position(scope(mailbox, event))
            if event.HasField("job_submitted") and now >= instant(event.job_submitted.deadline):
                outcome(row, "dead", "EXPIRED", now)
            elif row.sequence != stream.sequence + 1:
                failed(row, "SEQUENCE_GAP", retryable=row.sequence > stream.sequence, now=now)
            else:
                # Roll back partial handler writes before retaining a failure for retry.
                with transaction.atomic():
                    handler(event)
                    if timezone.now() >= row.lease_until:
                        raise ContractError(w.DEADLINE_EXCEEDED)
                stream.sequence = row.sequence
                stream.save(update_fields=("sequence",))
                outcome(row, "done", "", now)
        except IntegrityError, DataError:
            outcome(row, "dead", "CONFLICT", now)
        except DatabaseError:
            raise
        except ContractError as exc:
            failed(
                row,
                w.Failure.Name(exc.code),
                retryable=exc.code in RETRYABLE or exc.code == w.DEADLINE_EXCEEDED,
                now=now,
            )
        except Exception:
            failed(row, "HANDLER_FAILURE", retryable=True, now=now)
        return row.state


def recover_one(subscription: str, route: EventRoute, handler: Handler) -> bool:
    """Also drains authenticated work after an operator replay or a crash before acknowledgement."""
    mailbox = "inbox." + subscriber_name(subscription)
    outside_transaction()
    record = (
        EventRecord.objects.filter(
            claimable(timezone.now()),
            mailbox=mailbox,
            producer=route.producer,
            audience=route.audience,
            tenant_id=route.tenant,
        )
        .order_by("available_at", "created_at")
        .values_list("pk", flat=True)
        .first()
    )
    if record is None:
        return False
    apply_record(record, subscription, route, handler)
    return True


async def consume_one(
    subscription: str,
    route: EventRoute,
    port: EventConsumer,
    handler: Handler,
    *,
    timeout: float = 1,
) -> bool:
    recovered = await database_call(recover_one, subscription, route, handler)
    delivery = await port.receive(route.audience, timeout=timeout)
    if delivery is None:
        return recovered
    # An unavailable DB or a cancelled process leaves the broker's pending entry recoverable.
    record_id = await database_call(stage, subscription, route, delivery.frame, delivery.peer)
    if record_id is None:
        await delivery.quarantine(w.BAD_INPUT)
        return True
    state = await database_call(apply_record, record_id, subscription, route, handler)
    if state == "done":
        await delivery.acknowledge()
    elif state == "dead":
        await delivery.quarantine(w.CONFLICT)
    else:
        await delivery.retry()
    return True
