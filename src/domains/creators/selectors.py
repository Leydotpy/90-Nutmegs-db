"""Read through the same live organization and stewardship checks as Studio writes."""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.utils import timezone

from domains.content.models import Episode

from .authority import Capability, Studio, authorize, operation, organization, steward
from .models import Invitation, Network, Stewardship, Transfer


@dataclass(frozen=True)
class ShowCard:
    id: UUID
    title: str
    status: str
    version: int
    stewardship_version: int


@dataclass(frozen=True)
class Page:
    results: tuple[ShowCard, ...]
    after: UUID | None


@operation()
def shows(
    studio: Studio,
    tenant: UUID,
    *,
    network: UUID | None = None,
    after: UUID | None = None,
    limit: int = 20,
) -> Page:
    authorize(studio, organization(tenant), Capability.READ)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Invalid Studio page size")
    rows = Stewardship.objects.select_related("show").filter(organization_id=tenant)
    if network:
        if not Network.objects.filter(pk=network, organization_id=tenant).exists():
            raise PermissionDenied
        rows = rows.filter(networkshow__network_id=network)
    if after:
        rows = rows.filter(pk__gt=after)
    entries = list(rows.order_by("pk")[: limit + 1])
    return Page(
        tuple(
            ShowCard(r.pk, r.show.title, r.show.status, r.show.version, r.version)
            for r in entries[:limit]
        ),
        entries[limit - 1].pk if len(entries) > limit else None,
    )


@operation()
def episode(studio: Studio, tenant: UUID, show_id: UUID, episode_id: UUID) -> Episode:
    steward(tenant, show_id)
    authorize(studio, organization(tenant), Capability.READ)
    row = Episode.objects.filter(pk=episode_id, show_id=show_id).first()
    if not row:
        raise PermissionDenied
    return row


@operation()
def invitations(studio: Studio, *, after: UUID | None = None) -> list[Invitation]:
    """Pending offers belong to an authenticated recipient, before team authorization."""
    studio.check(Capability.READ)
    rows = Invitation.objects.select_related("organization").filter(
        recipient_id=studio.subject,
        accepted_at=None,
        revoked_at=None,
        expires_at__gt=timezone.now(),
    )
    if after:
        rows = rows.filter(pk__gt=after)
    return list(rows.order_by("pk")[:25])


@operation()
def transfers(studio: Studio, tenant: UUID, *, after: UUID | None = None) -> list[Transfer]:
    authorize(studio, organization(tenant), Capability.TRANSFER)
    rows = Transfer.objects.select_related("origin").filter(
        destination_id=tenant, accepted_at=None, revoked_at=None, expires_at__gt=timezone.now()
    )
    if after:
        rows = rows.filter(pk__gt=after)
    return list(rows.order_by("pk")[:25])
