"""Durable verified intake, independent readback and scoped operator recovery."""

import hashlib
from datetime import timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from domains.commerce import memberships
from domains.commerce.authority import Operator
from domains.commerce.records import identifier

from . import settlement
from .models import (
    CheckoutIntent,
    Kind,
    LedgerEntry,
    ProviderBillingEvent,
    Reason,
    Reconciliation,
    State,
)
from .provider import (
    Fact,
    Gateway,
    Merchant,
    Notice,
    Signed,
    Unavailable,
    order_of,
    outside_transaction,
    remote,
)


def _notice(merchant: Merchant, notice: Notice) -> None:
    if (
        not isinstance(notice, Notice)
        or notice.merchant != merchant.account
        or not isinstance(notice.kind, Kind)
    ):
        raise PermissionDenied
    identifier(notice.event)
    identifier(notice.reference)


def _authenticate(gateway: Gateway, body: bytes, signature: str) -> Notice:
    if (
        type(body) is bytes
        and 0 < len(body) <= 65536
        and type(signature) is str
        and 0 < len(signature) <= 512
    ):
        try:
            signed = gateway.adapter.verify(body, signature)
            if isinstance(signed, Signed) and abs(timezone.now() - signed.signed_at) <= timedelta(
                minutes=5
            ):
                _notice(gateway.merchant, signed.notice)
                return signed.notice
        except Exception:
            # Never propagate provider errors, malformed JSON or signature material.
            pass
    raise PermissionDenied


def _intent(merchant: Merchant, notice: Notice) -> CheckoutIntent:
    intent = (
        CheckoutIntent.objects.select_for_update(of=("self",))
        .select_related("price__plan")
        .filter(pk=notice.reference)
        .first()
    )
    if not intent:
        raise PermissionDenied
    order_of(intent, merchant)
    return intent


def _event(
    intent: CheckoutIntent, notice: Notice, payload_hash: str, *, recovered: bool
) -> tuple[ProviderBillingEvent, bool]:
    event, created = ProviderBillingEvent.objects.select_for_update().get_or_create(
        provider=intent.provider,
        external_event_id=notice.event,
        defaults={
            "checkout": intent,
            "event_type": notice.kind,
            "payload_hash": payload_hash,
            "recovered": recovered,
        },
    )
    if (
        event.checkout_id != intent.pk
        or event.event_type != notice.kind
        or (not recovered and not event.recovered and event.payload_hash != payload_hash)
    ):
        raise PermissionDenied
    return event, created


def _read(gateway: Gateway, notice: Notice) -> Fact | None:
    try:
        result = remote(lambda timeout: gateway.adapter.read(notice, timeout=timeout))
    except Unavailable:
        return None
    return result


def _apply(
    intent: CheckoutIntent,
    event: ProviderBillingEvent,
    notice: Notice,
    merchant: Merchant,
    fact: Fact | None,
) -> State:
    if event.processed_at:
        return State(event.status)
    event.attempt_count += 1
    event.status = State.HELD
    try:
        with transaction.atomic():
            if fact is None:
                raise settlement.Hold(Reason.UNAVAILABLE)
            settlement.validate(fact, notice, order_of(intent, merchant))
            event.status = settlement.apply(intent, event, fact)
    except settlement.Hold as exc:
        event.last_error = exc.reason
    except ValidationError, memberships.Conflict, IntegrityError:
        event.last_error = Reason.TRANSITION
    else:
        event.last_error = ""
        event.processed_at = timezone.now()
    event.save(update_fields=["attempt_count", "status", "last_error", "processed_at"])
    return State(event.status)


def receive(gateway: Gateway, body: bytes, signature: str) -> State:
    """A replay only returns the durable outcome. Operators can redrive held receipts."""
    outside_transaction()
    notice = _authenticate(gateway, body, signature)
    payload_hash = hashlib.sha256(body).hexdigest()
    with transaction.atomic():
        intent = _intent(gateway.merchant, notice)
        event, created = _event(intent, notice, payload_hash, recovered=False)
        if not created:
            return State(event.status)
    # Ingress is committed even if the process stops here or the external service fails.
    fact = _read(gateway, notice)
    with transaction.atomic():
        intent = _intent(gateway.merchant, notice)
        event = ProviderBillingEvent.objects.select_for_update().get(pk=event.pk)
        return _apply(intent, event, notice, gateway.merchant, fact)


def _authorize(operator: Operator, merchant: Merchant) -> UUID:
    if operator.tenant != merchant.tenant:
        raise PermissionDenied
    return operator.check()


def reconcile(operator: Operator, gateway: Gateway, notice: Notice) -> State:
    """Re-read a held or missing event. The caller has no amount, status or period input."""
    outside_transaction()
    merchant = gateway.merchant
    _notice(merchant, notice)
    with transaction.atomic():
        actor = _authorize(operator, merchant)
        intent = _intent(merchant, notice)
        if actor == intent.user_id:
            raise PermissionDenied
    fact = _read(gateway, notice)
    with transaction.atomic():
        if _authorize(operator, merchant) != actor:
            raise PermissionDenied
        intent = _intent(merchant, notice)
        # A guessed event ID must never reserve a provider replay key.
        if fact is None:
            raise Unavailable("Reconciliation unavailable.")
        try:
            settlement.validate(fact, notice, order_of(intent, merchant))
        except settlement.Hold, ValidationError:
            raise PermissionDenied from None
        event, _ = _event(intent, notice, settlement.digest(fact), recovered=True)
        Reconciliation.objects.create(event=event, actor_id=actor)
        return _apply(intent, event, notice, merchant, fact)


@transaction.atomic
def totals(operator: Operator, merchant: Merchant) -> dict[str, tuple[int, int]]:
    """At most one count and signed net per supported currency."""
    _authorize(operator, merchant)
    entries = LedgerEntry.objects.filter(
        provider=merchant.provider,
        checkout__merchant=merchant.account,
    ).exclude(amount_minor=0)
    if merchant.tenant is None:
        entries = entries.filter(checkout__price__plan__organization_id__isnull=True)
    else:
        entries = entries.filter(checkout__price__plan__organization_id=merchant.tenant)
    return {
        row["currency"]: (row["entries"], int(row["net"]))
        for row in entries.values("currency").annotate(entries=Count("id"), net=Sum("amount_minor"))
    }
