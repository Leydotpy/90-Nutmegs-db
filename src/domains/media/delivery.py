"""Public presentation is distinct from the private upload and the catalogue entry."""

from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef, Q

from domains.content.selectors import Feed, detail

from .intents import PLATFORM
from .models import Access, AssetVersion, Role, State
from .ports import Reference, Unavailable
from .services import TIMEOUT, outside_transaction, trusted_url


@dataclass(frozen=True)
class PublicVariant:
    ref: Reference
    variant_id: UUID
    role: str
    sha256: str


@dataclass(frozen=True)
class PublicCopy:
    variant: PublicVariant
    url: str


class PublicEdge(Protocol):
    """Resolve separately approved immutable copies on a configured custom domain."""

    origin: str

    def resolve(self, variant: PublicVariant, *, timeout: float) -> PublicCopy: ...


def select(show_id: UUID, episode_id: UUID | None, role: Role) -> PublicVariant | None:
    if role not in (Role.ARTWORK, Role.PREVIEW, Role.RENDITION, Role.CAPTION, Role.WAVEFORM):
        return None
    feed = Feed("episode", show_id) if episode_id else Feed("show")
    if detail(feed, episode_id or show_id) is None:
        return None
    # Withdrawing a replacement must not resurrect an older public revision.
    newer = AssetVersion.objects.filter(
        asset_id=OuterRef("asset_id"),
        revision__gt=OuterRef("revision"),
        registration__isnull=False,
    )
    row = (
        AssetVersion.objects.filter(
            ~Exists(newer),
            Q(asset__source=None)
            | Q(asset__source__state=State.READY, asset__source__asset__source=None),
            Q(asset__episode_id=episode_id) if episode_id else Q(asset__episode__isnull=True),
            asset__show_id=show_id,
            asset__tenant_id=PLATFORM,
            asset__access=Access.PUBLIC,
            state=State.READY,
            registration__variant__role=role,
        )
        .select_related("registration__variant", "location")
        .order_by("-created_at", "-pk")
        .first()
    )
    if not row:
        return None
    ref = Reference(PLATFORM, row.asset_id, row.revision, row.location.pk)
    return PublicVariant(ref, row.registration.variant.pk, role, row.registration.sha256)


def public_url(show_id: UUID, episode_id: UUID | None, role: Role, edge: PublicEdge) -> str:
    outside_transaction()
    variant = select(show_id, episode_id, role)
    if not variant:
        raise PermissionDenied
    try:
        result = edge.resolve(variant, timeout=TIMEOUT)
    except OSError, Unavailable:
        raise Unavailable("Public copy unavailable.") from None
    if (
        result.variant != variant
        or not trusted_url(result.url, edge.origin)
        or edge.origin.endswith(".cloudflarestorage.com")
        or urlsplit(result.url).query
        or select(show_id, episode_id, role) != variant
    ):
        raise PermissionDenied
    return result.url


def protected_url(version_id: UUID, action: str) -> str:
    """DJ-12 has no approved entitlement binding. Deny every protected action."""
    raise PermissionDenied
