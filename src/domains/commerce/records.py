"""Serialize on the actor or source before reading the receipt. No network effects."""

import hashlib
import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from config.telemetry import correlation_id
from domains.content.commands import Conflict

from .models import CODE, CommerceAudit, Subscription


def identifier(value: UUID) -> None:
    if not isinstance(value, UUID) or not value.int:
        raise ValidationError("A nonzero UUID is required.")


def code(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(CODE, value):
        raise ValidationError("Invalid stable code.")
    return value


def window(start, end) -> None:
    if timezone.is_naive(start) or timezone.is_naive(end) or start >= end:
        raise ValidationError("An ordered, offset-aware period is required.")


@contextmanager
def mutation() -> Iterator[None]:
    try:
        with transaction.atomic():
            yield
    except IntegrityError as exc:
        if getattr(exc.__cause__, "sqlstate", None) == "23505":
            raise Conflict("commerce_conflict") from exc
        raise
    except PermissionDenied:
        # No account, tenant, target or payment data in operational logs.
        logging.getLogger(__name__).warning("Commercial operation denied")
        raise


@dataclass(frozen=True)
class Receipt:
    actor: UUID
    tenant: UUID | None
    key: UUID
    operation: str

    def find(self, *values: object) -> tuple[UUID | None, str]:
        identifier(self.key)
        encoded = json.dumps([self.tenant, self.operation, *values], default=str, sort_keys=True)
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        prior = CommerceAudit.objects.filter(actor_id=self.actor, key=self.key).first()
        if prior and prior.fingerprint != digest:
            raise Conflict("idempotency_conflict")
        return (prior.object_id if prior else None), digest

    def save(
        self,
        obj: UUID,
        digest: str,
        *,
        version: int = 1,
        reason: str = "authorized",
        period: Subscription | None = None,
    ) -> None:
        correlation = correlation_id.get()
        CommerceAudit.objects.create(
            actor_id=self.actor,
            organization_id=self.tenant,
            key=self.key,
            operation=self.operation,
            object_id=obj,
            fingerprint=digest,
            correlation_id=UUID(correlation) if correlation else uuid4(),
            version=version,
            reason=reason,
            start=period.start if period else None,
            end=period.end if period else None,
            grace_until=period.grace_until if period else None,
            cancel_at_end=period.cancel_at_end if period else False,
        )
