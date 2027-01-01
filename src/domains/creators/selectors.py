"""Read through the same live organization and stewardship checks as Studio writes."""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied

from domains.content.models import Episode

from .authority import Capability, Studio, authorize, operation, organization, steward
from .models import Network, Stewardship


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
