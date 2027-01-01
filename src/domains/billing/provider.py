"""Internal v1 boundary. Only an installed, merchant-bound adapter may implement it."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import wraps
from time import monotonic
from typing import Protocol
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction

from domains.commerce.records import code, identifier

from .models import CheckoutIntent, Kind


@dataclass(frozen=True)
class Merchant:
    provider: str
    account: UUID
    tenant: UUID | None
    checkout_host: str

    def __post_init__(self):
        code(self.provider)
        identifier(self.account)
        if self.tenant is not None:
            identifier(self.tenant)


@dataclass(frozen=True)
class Order:
    reference: UUID
    merchant: UUID
    customer: UUID
    price: UUID
    amount_minor: int
    currency: str
    interval: str


@dataclass(frozen=True, repr=False)
class Hosted:
    order: Order
    url: str
    expires: datetime


@dataclass(frozen=True)
class Notice:
    merchant: UUID
    reference: UUID
    event: UUID
    kind: Kind


@dataclass(frozen=True)
class Signed:
    notice: Notice
    signed_at: datetime


@dataclass(frozen=True, repr=False)
class Fact:
    """Authenticated readback. IDs are stable opaque crosswalk keys, never client fields."""

    notice: Notice
    order: Order
    agreement: UUID
    operation: UUID
    sequence: int
    amount_minor: int
    start: datetime
    end: datetime
    original: UUID | None = None
    grace_until: datetime | None = None


class Provider(Protocol):
    def checkout(self, order: Order, *, timeout: float) -> Hosted:
        """Reuse order.reference as the provider idempotency key."""
        ...

    def verify(self, body: bytes, signature: str) -> Signed:
        """Local verification on exact bytes before parsing. Bind the timestamp too."""
        ...

    def read(self, notice: Notice, *, timeout: float) -> Fact:
        """Independently verify the full operation against the configured account."""
        ...


@dataclass(frozen=True)
class Gateway:
    merchant: Merchant
    adapter: Provider = field(repr=False)


class Unavailable(Exception):
    """Safe for a bounded retry with unchanged identifiers."""


def audited[**P, T](command: Callable[P, T]) -> Callable[P, T]:
    @wraps(command)
    def run(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return command(*args, **kwargs)
        except PermissionDenied:
            logging.getLogger(__name__).warning(
                "Billing operation denied", extra={"event": "billing_denied"}
            )
            raise

    return run


def outside_transaction() -> None:
    if not transaction.get_autocommit():
        raise RuntimeError("Billing I/O requires autocommit.")


def remote[T](request: Callable[[float], T]) -> T:
    outside_transaction()
    budget = 3.0
    deadline = monotonic() + budget
    try:
        result = request(budget)
        if monotonic() <= deadline:
            return result
    except Exception:
        # SDK exceptions can include authorization headers, signatures or request bodies.
        pass
    raise Unavailable("Provider unavailable.")


def order_of(intent: CheckoutIntent, merchant: Merchant) -> Order:
    price = intent.price
    if (
        merchant.account != intent.merchant
        or merchant.provider != intent.provider
        or merchant.tenant != price.plan.organization_id
    ):
        raise PermissionDenied
    return Order(
        intent.pk,
        intent.merchant,
        intent.customer,
        price.pk,
        price.amount_minor,
        price.currency,
        price.interval,
    )
