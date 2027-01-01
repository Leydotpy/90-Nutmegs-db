"""Serialized, replay-safe ledger and commerce effects. No network calls."""

import hashlib
import json
from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from django.db.models import Sum
from django.utils import timezone

from domains.commerce import memberships
from domains.commerce.models import Status, Subscription
from domains.commerce.records import identifier, window

from .models import CheckoutIntent, Kind, LedgerEntry, ProviderBillingEvent, Reason, State
from .provider import Fact, Notice, Order


class Hold(Exception):
    def __init__(self, reason: Reason):
        self.reason = reason


def require(condition: bool, reason: Reason = Reason.MISMATCH) -> None:
    if not condition:
        raise Hold(reason)


def digest(fact: Fact) -> str:
    # Separate delivery IDs can report the same upstream operation.
    values = asdict(fact)
    del values["notice"]["event"]
    return hashlib.sha256(json.dumps(values, default=str, sort_keys=True).encode()).hexdigest()


def validate(fact: Fact, notice: Notice, order: Order) -> None:
    require(isinstance(fact, Fact) and fact.notice == notice and fact.order == order)
    require(type(fact.order.amount_minor) is int)
    identifier(fact.operation)
    identifier(fact.agreement)
    require(type(fact.sequence) is int and 1 <= fact.sequence < 2**63)
    require(type(fact.amount_minor) is int)
    require(isinstance(fact.start, datetime) and isinstance(fact.end, datetime))
    window(fact.start, fact.end)
    if fact.grace_until is not None:
        require(notice.kind == Kind.FAILED and isinstance(fact.grace_until, datetime))
        window(fact.end, fact.grace_until)
    if notice.kind in (Kind.REFUND, Kind.CHARGEBACK):
        require(0 < fact.amount_minor <= order.amount_minor and isinstance(fact.original, UUID))
        return
    require(fact.original is None)
    require(fact.amount_minor == (order.amount_minor if notice.kind == Kind.PAID else 0))


def _reversal(entry: LedgerEntry, fact: Fact, row: Subscription | None) -> Status | None:
    payments = LedgerEntry.objects.filter(checkout=entry.checkout, kind=Kind.PAID)
    if fact.original is None:
        raise Hold(Reason.MISMATCH)
    payment = payments.filter(operation=fact.original).first()
    if not payment or row is None:
        raise Hold(Reason.MISMATCH)
    prior = LedgerEntry.objects.filter(original=payment).aggregate(net=Sum("amount_minor"))
    balance = payment.amount_minor + (prior["net"] or 0) - fact.amount_minor
    require(balance >= 0)
    entry.original = payment
    entry.amount_minor = -fact.amount_minor
    if row.status in memberships.END or payments.filter(sequence__gt=payment.sequence).exists():
        return None
    # Partial refunds preserve paid access. Any dispute on the current payment closes it.
    return Status.CANCELED if balance == 0 or entry.kind == Kind.CHARGEBACK else None


def _transition(entry: LedgerEntry, fact: Fact, row: Subscription | None) -> Status | None:
    kind = entry.kind
    if kind in (Kind.REFUND, Kind.CHARGEBACK):
        return _reversal(entry, fact, row)
    if kind == Kind.TRIAL:
        require(row is None, Reason.TRANSITION)
        return Status.TRIALING
    if kind == Kind.PAID:
        if row:
            require(not row.cancel_at_end and row.status not in memberships.END, Reason.TRANSITION)
            if row.status in (Status.ACTIVE, Status.PAST_DUE):
                require(fact.end > row.end, Reason.TRANSITION)
        return Status.ACTIVE
    if kind == Kind.FAILED and (not row or row.status == Status.PENDING):
        require(fact.grace_until is None, Reason.TRANSITION)
        return None if row else Status.PENDING
    if not row or row.status in memberships.END or (row.start, row.end) != (fact.start, fact.end):
        raise Hold(Reason.TRANSITION)
    if kind == Kind.FAILED:
        require(row.end <= timezone.now() and not row.cancel_at_end, Reason.TRANSITION)
        return Status.PAST_DUE
    if kind == Kind.CANCEL:
        return Status.CANCELED
    if kind == Kind.EXPIRE:
        require((row.grace_until or row.end) <= timezone.now(), Reason.TRANSITION)
        return Status.EXPIRED
    require(
        kind in (Kind.CANCEL_AT_END, Kind.RESUME)
        and row.status in (Status.TRIALING, Status.ACTIVE),
        Reason.TRANSITION,
    )
    require(row.cancel_at_end == (kind == Kind.RESUME), Reason.TRANSITION)
    return Status(row.status)


def apply(intent: CheckoutIntent, event: ProviderBillingEvent, fact: Fact) -> State:
    """Caller holds the intent and event locks and a rollback savepoint."""
    fingerprint = digest(fact)
    previous = LedgerEntry.objects.filter(
        provider=intent.provider, operation=fact.operation
    ).first()
    if previous:
        require(previous.checkout_id == intent.pk and previous.fingerprint == fingerprint)
        return State.DUPLICATE
    last = LedgerEntry.objects.filter(checkout=intent).order_by("-sequence").first()
    require(fact.sequence == (last.sequence + 1 if last else 1), Reason.SEQUENCE)
    require(last is None or last.agreement == fact.agreement)
    entry = LedgerEntry(
        checkout=intent,
        event=event,
        provider=intent.provider,
        agreement=fact.agreement,
        operation=fact.operation,
        sequence=fact.sequence,
        kind=event.event_type,
        amount_minor=fact.amount_minor,
        currency=fact.order.currency,
        fingerprint=fingerprint,
    )
    row = Subscription.objects.filter(source_id=intent.pk).first()
    if row:
        require(row.user_id == intent.user_id and row.price_id == intent.price_id)
    status = _transition(entry, fact, row)
    entry.save(force_insert=True)
    if status is not None:
        closing = status in memberships.END and row is not None
        memberships.apply_period(
            memberships.VerifiedPeriod(
                source=intent.pk,
                evidence=event.pk,
                sequence=row.version + 1 if row else 1,
                user=intent.user_id,
                price=intent.price_id,
                status=status,
                start=row.start if row and closing else fact.start,
                end=row.end if row and closing else fact.end,
                grace_until=fact.grace_until,
                cancel_at_end=entry.kind == Kind.CANCEL_AT_END,
            )
        )
    return State.APPLIED
