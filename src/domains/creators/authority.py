"""Only the trusted Studio resource adapter supplies the current access grant."""

import hashlib
import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from config.telemetry import correlation_id
from domains.content.commands import Conflict, Mandate
from domains.content.models import Ownership, Show
from domains.identity.account_state import verified_owner
from domains.identity.models import User

from .models import CreatorAudit, Membership, Organization, Role, Stewardship


class Capability(StrEnum):
    READ = "studio.read"
    EDIT = "studio.edit"
    MEDIA = "studio.media"
    PUBLISH = "studio.publish"
    TEAM = "studio.team"
    NETWORK = "studio.network"
    TRANSFER = "studio.transfer"
    COMMERCE = "studio.commerce"


CAPABILITIES = {
    Role.ADMIN: {
        Capability.READ,
        Capability.EDIT,
        Capability.MEDIA,
        Capability.TEAM,
        Capability.NETWORK,
    },
    Role.PUBLISHER: {Capability.READ, Capability.PUBLISH},
    Role.EDITOR: {Capability.READ, Capability.EDIT, Capability.MEDIA},
    Role.PRODUCER: {Capability.READ, Capability.MEDIA},
    Role.VIEWER: {Capability.READ},
}
STEP_UP = {Capability.TEAM, Capability.PUBLISH, Capability.TRANSFER, Capability.COMMERCE}
FRESH = timedelta(minutes=5)


class StepUpRequired(PermissionDenied):
    pass


@dataclass(frozen=True)
class Access:
    """Verified, unrevoked, resource-bound access with issuer-attested factor evidence."""

    subject: UUID
    grant_id: UUID
    issuer: str
    client: str
    resource: str
    scopes: frozenset[str]
    expires_at: datetime
    method: str = ""
    proved_at: datetime | None = None


@dataclass(frozen=True)
class Studio:
    subject: UUID
    grant_id: UUID
    resource: str
    reload: Callable[[UUID], Access | None]

    def check(self, capability: Capability) -> Access:
        account(self.subject)
        grant = self.reload(self.grant_id)
        now = timezone.now()
        if (
            not grant
            or grant.subject != self.subject
            or not self.grant_id.int
            or grant.grant_id != self.grant_id
            or grant.issuer != settings.AUTH_ISSUER
            or grant.client != "90nutmegs-studio"
            or not self.resource
            or grant.resource != self.resource
            or capability not in grant.scopes
            or timezone.is_naive(grant.expires_at)
            or grant.expires_at <= now
        ):
            raise PermissionDenied
        if capability in STEP_UP and (
            grant.method not in ("totp", "webauthn")
            or grant.proved_at is None
            or timezone.is_naive(grant.proved_at)
            or not grant.proved_at <= now < grant.proved_at + FRESH
        ):
            raise StepUpRequired
        return grant


@contextmanager
def operation() -> Iterator[None]:
    try:
        with transaction.atomic():
            yield
    except PermissionDenied:
        logging.getLogger(__name__).warning(
            "Studio operation denied", extra={"event": "studio_denied"}
        )
        raise


def account(subject: UUID) -> None:
    user = User.objects.select_for_update().filter(pk=subject, is_active=True).first()
    if not user or verified_owner(user.email) != user:
        raise PermissionDenied


def organization(tenant: UUID) -> Organization:
    org = Organization.objects.select_for_update().filter(pk=tenant).first()
    if org is None:
        raise PermissionDenied
    return org


def steward(tenant: UUID, show_id: UUID) -> Stewardship:
    if (
        not Show.objects.select_for_update()
        .filter(pk=show_id, ownership=Ownership.ORGANIZATION)
        .exists()
    ):
        raise PermissionDenied
    row = (
        Stewardship.objects.select_for_update()
        .filter(show_id=show_id, organization_id=tenant)
        .first()
    )
    if row is None:
        raise PermissionDenied
    return row


def permission(org: Organization, subject: UUID, capability: Capability) -> Mandate:
    """Also used by scheduled work after locking the organization and current account."""
    if subject == org.owner_id:
        return Mandate(subject, org.id, 1)
    member = (
        Membership.objects.select_for_update()
        .filter(organization=org, profile_id=subject, active=True)
        .first()
    )
    if not member or capability not in CAPABILITIES[Role(member.role)]:
        raise PermissionDenied
    return Mandate(subject, member.id, member.version)


def authorize(studio: Studio, org: Organization, capability: Capability) -> Mandate:
    studio.check(capability)
    return permission(org, studio.subject, capability)


def expect(actual: int, expected: int) -> None:
    if type(expected) is not int or expected != actual:
        raise Conflict("stale_version")


def label(value: str, maximum: int = 120) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValidationError("Invalid creator metadata.")
    return value.strip()


def log(
    actor: UUID,
    tenant: UUID | None,
    action: str,
    resource: UUID,
    version: int = 1,
    *,
    previous: UUID | None = None,
    key: UUID | None = None,
    fingerprint: str = "",
) -> None:
    request = correlation_id.get()
    CreatorAudit.objects.create(
        correlation_id=UUID(request) if request else uuid4(),
        actor_id=actor,
        organization_id=tenant,
        previous_organization_id=previous,
        action=action,
        object_id=resource,
        version=version,
        retry_key=key,
        fingerprint=fingerprint,
    )


def retry(
    studio: Studio, tenant: UUID | None, action: str, key: UUID, *intent: object
) -> tuple[UUID | None, str]:
    if not isinstance(key, UUID) or not key.int:
        raise ValidationError("A retry UUID is required.")
    digest = hashlib.sha256(
        json.dumps([tenant, action, *intent], default=str, sort_keys=True).encode()
    ).hexdigest()
    found = CreatorAudit.objects.filter(actor_id=studio.subject, retry_key=key).first()
    if found and found.fingerprint != digest:
        raise Conflict("idempotency_conflict")
    return (found.object_id if found else None), digest
