"""DJ-06F identity-binding port and its PostgreSQL qualification adapter."""

from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from .models import GuestReference


class GuestBindingPort(Protocol):
    def issue(self) -> str: ...
    def bind(self, reference: str, verified_owner: UUID) -> bool: ...


class PostgresGuestBindings:
    def issue(self) -> str:
        now = timezone.now()
        GuestReference.objects.filter(expires__lte=now).delete()
        reference = token_urlsafe(32)
        GuestReference.objects.create(
            digest=sha256(reference.encode()).hexdigest(), expires=now + timedelta(days=7)
        )
        return reference

    @transaction.atomic
    def bind(self, reference: str, verified_owner: UUID) -> bool:
        guest = (
            GuestReference.objects.select_for_update()
            .filter(digest=sha256(reference.encode()).hexdigest(), expires__gt=timezone.now())
            .first()
        )
        if not guest or guest.owner_id not in (None, verified_owner):
            return False
        if guest.owner_id is None:
            guest.owner_id = verified_owner
            guest.save(update_fields=["owner"])
        return True


bindings: GuestBindingPort = PostgresGuestBindings()
