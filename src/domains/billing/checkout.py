"""A reserved checkout can be retried, but it never confers a right."""

import re
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from domains.commerce.models import Plan, Price
from domains.commerce.policy import Listener
from domains.commerce.records import identifier

from .models import CheckoutIntent
from .provider import (
    Gateway,
    Hosted,
    Merchant,
    Order,
    Unavailable,
    audited,
    order_of,
    outside_transaction,
    remote,
)

LIFETIME = timedelta(minutes=15)


@transaction.atomic
def _reserve(listener: Listener, merchant: Merchant, price_id: UUID, key: UUID) -> CheckoutIntent:
    # Listener.current locks the live user, serializing creation and quota checks.
    listener.current("listener.billing")
    price = Price.objects.filter(pk=price_id).first()
    if not price:
        raise PermissionDenied
    plan = Plan.objects.select_for_update().get(pk=price.plan_id)
    price = Price.objects.select_for_update().get(pk=price_id)
    if (
        plan.organization_id != merchant.tenant
        or plan.retired_at
        or price.retired_at
        or not price.amount_minor
    ):
        raise PermissionDenied
    intents = CheckoutIntent.objects.filter(user_id=listener.subject)
    intent = intents.filter(key=key).first()
    cutoff = timezone.now() - LIFETIME
    if intent:
        if intent.price_id != price_id or intent.created_at <= cutoff:
            raise ValidationError("Checkout conflict.")
        order_of(intent, merchant)
        return intent
    if intents.filter(created_at__gt=cutoff).count() >= 5:
        raise ValidationError("Checkout limit.")
    return CheckoutIntent.objects.create(
        user_id=listener.subject,
        price=price,
        key=key,
        provider=merchant.provider,
        merchant=merchant.account,
    )


def _valid(hosted: Hosted, order: Order, intent: CheckoutIntent, merchant: Merchant) -> bool:
    try:
        url = hosted.url
        parts = urlsplit(url)
        return (
            hosted.order == order
            and type(hosted.order.amount_minor) is int
            and len(url) <= 2048
            and re.fullmatch(r"[a-z0-9.-]+", merchant.checkout_host) is not None
            and url.isascii()
            and url.isprintable()
            and " " not in url
            and "\\" not in url
            and parts.scheme == "https"
            and parts.netloc == merchant.checkout_host
            and parts.path.startswith("/")
            and not parts.path.startswith("//")
            and not parts.fragment
            and timezone.now() < hosted.expires <= intent.created_at + LIFETIME
        )
    except AttributeError, TypeError, ValueError:
        return False


@audited
def checkout(listener: Listener, gateway: Gateway, price: UUID, *, key: UUID) -> Hosted:
    outside_transaction()
    identifier(price)
    identifier(key)
    merchant = gateway.merchant
    intent = _reserve(listener, merchant, price, key)
    order = order_of(intent, merchant)
    hosted = remote(lambda timeout: gateway.adapter.checkout(order, timeout=timeout))
    # Discard a capability after a concurrent retirement or access revocation.
    current = _reserve(listener, merchant, price, key)
    if current.pk != intent.pk or not _valid(hosted, order, current, merchant):
        raise Unavailable("Invalid checkout response.")
    return hosted
