"""Public presentation is distinct from the private upload and the catalogue entry."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from domains.content.models import Show
from domains.content.selectors import Feed, detail
from nutmegs.contracts.v1 import services_pb2 as wire

from .intents import PLATFORM, audit
from .models import Access, AssetVersion, Kind, Role, State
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


@dataclass(frozen=True)
class Permit:
    """Short-lived internal scope from the application policy. Never accepted from clients."""

    tenant: UUID | None
    show: UUID
    episode: UUID
    revision: int
    generation: int | None
    actor: UUID | None
    audience: str
    action: str
    expires_at: datetime | None
    basis: UUID | None
    source: UUID | None
    preview_ms: int
    device: UUID | None
    early: bool


@dataclass(frozen=True)
class SigningRequest:
    permit: Permit
    ref: Reference
    variant: UUID
    sha256: str
    expires_at: datetime
    request_id: UUID
    deadline: datetime

    def command(self) -> wire.ControlCommand:
        """DJ-04 transport projection. The trusted signer retains the finer product scope."""
        use = {
            "preview": wire.READ_PREVIEW,
            "download": wire.READ_DOWNLOAD,
            "stream": wire.READ_STREAM,
            "ad_free": wire.READ_STREAM,
            "view_video": wire.READ_STREAM,
        }[self.permit.action]
        command = wire.ControlCommand(
            schema_version=1,
            request_id=str(self.request_id),
            tenant_id=str(self.ref.tenant_id),
            capability=wire.Capability(operation=wire.STORAGE_DELIVER, profile_version=1),
            storage=wire.StorageIntent(object=self.ref.message(), use=use),
        )
        command.storage.grant_until.FromDatetime(self.expires_at)
        command.deadline.FromDatetime(self.deadline)
        return command


@dataclass(frozen=True)
class Signed:
    request: SigningRequest
    url: str = field(repr=False)


class ProtectedEdge(Protocol):
    """A qualified edge must bind the exact object, audience, action, device and expiry."""

    origin: str

    def sign(self, request: SigningRequest, *, timeout: float) -> Signed: ...


def _revision(version_id: UUID, permit: Permit) -> AssetVersion:
    newer = AssetVersion.objects.filter(
        asset_id=OuterRef("asset_id"), revision__gt=OuterRef("revision"), registration__isnull=False
    )
    row = (
        AssetVersion.objects.select_for_update(of=("self",))
        .select_related("asset", "registration__variant", "location")
        .filter(
            ~Exists(newer),
            pk=version_id,
            state=State.READY,
            asset__tenant_id=permit.show if permit.tenant else PLATFORM,
            asset__show_id=permit.show,
            asset__episode_id=permit.episode,
            registration__variant__isnull=False,
            location__resource__isnull=False,
        )
        .first()
    )
    if not row:
        raise PermissionDenied
    return row


def _representation(row: AssetVersion, permit: Permit) -> None:
    # Never sign source originals, private uploads, or a master cut down by a client range.
    asset, variant = row.asset, row.registration.variant
    if not asset.source_id or (permit.tenant and asset.source_id != permit.source):
        raise PermissionDenied
    source = _revision(asset.source_id, permit)
    if (
        source.asset.source_id
        or source.registration.variant.role != Role.MASTER
        or source.asset.access != asset.access
        or source.asset.kind != asset.kind
        or asset.access not in (Access.PREMIUM, Access.MEMBERS, Access.EARLY, Access.AD_FREE)
        or asset.kind not in (Kind.AUDIO, Kind.VIDEO)
        or not variant.duration_ms
    ):
        raise PermissionDenied
    if permit.action == "preview":
        if (
            variant.role != Role.PREVIEW
            or variant.duration_ms > permit.preview_ms
            or not source.registration.variant.duration_ms
            or variant.duration_ms >= source.registration.variant.duration_ms
            or row.registration.sha256 == source.registration.sha256
        ):
            raise PermissionDenied
        return
    if (
        not permit.actor
        or not permit.basis
        or variant.role != Role.RENDITION
        or (asset.access == Access.AD_FREE) != (permit.action == "ad_free")
        or (asset.access == Access.EARLY and not permit.early)
        or (asset.kind == Kind.VIDEO) != (permit.action == "view_video")
        or (permit.action == "download" and not permit.device)
    ):
        raise PermissionDenied


@transaction.atomic
def _request(
    version_id: UUID,
    action: str,
    authorize: Callable[[], Permit],
    show: UUID,
    *,
    previous: SigningRequest | None = None,
) -> SigningRequest:
    if not Show.objects.select_for_update().filter(pk=show).exists():
        raise PermissionDenied
    grant = authorize()
    if grant.action != action or grant.show != show:
        raise PermissionDenied
    row = _revision(version_id, grant)
    _representation(row, grant)
    now = timezone.now()
    ceiling = now + timedelta(seconds=60 if action == "preview" else 300)
    expires_at = min(ceiling, grant.expires_at or ceiling)
    if previous:
        expires_at = min(expires_at, previous.expires_at)
    deadline = previous.deadline if previous else min(expires_at, now + timedelta(seconds=TIMEOUT))
    if expires_at <= now or deadline <= now:
        raise PermissionDenied
    request = SigningRequest(
        grant,
        Reference(row.asset.tenant_id, row.asset_id, row.revision, row.location.pk),
        row.registration.variant.id,
        row.registration.sha256,
        expires_at,
        previous.request_id if previous else uuid4(),
        deadline,
    )
    if previous:
        if request != previous:
            raise PermissionDenied
        audit(row, "delivery." + action, grant.actor)
    return request


def protected_url(
    version_id: UUID,
    action: str,
    *,
    show: UUID | None = None,
    authorize: Callable[[], Permit] | None = None,
    edge: ProtectedEdge | None = None,
) -> Signed:
    """Both authorization transactions run locally. Storage receives a single bounded request."""
    if (
        not edge
        or not authorize
        or not show
        or action not in ("stream", "preview", "download", "ad_free", "view_video")
    ):
        raise PermissionDenied
    outside_transaction()
    request = _request(version_id, action, authorize, show)
    origin = edge.origin
    if not trusted_url(f"https://{origin}/check", origin) or origin.endswith(
        ".cloudflarestorage.com"
    ):
        raise PermissionDenied
    try:
        remaining = (request.deadline - timezone.now()).total_seconds()
        if remaining <= 0:
            raise Unavailable
        signed = edge.sign(request, timeout=min(TIMEOUT, remaining))
    except OSError, Unavailable:
        raise Unavailable("Protected delivery unavailable.") from None
    if (
        not isinstance(signed, Signed)
        or signed.request != request
        or not trusted_url(signed.url, origin)
    ):
        raise PermissionDenied
    url = urlsplit(signed.url)
    if url.path != f"/v1/{request.variant}/{action}" or not re.fullmatch(
        r"token=[A-Za-z0-9._~-]{16,2048}", url.query
    ):
        raise PermissionDenied
    _request(version_id, action, authorize, show, previous=request)
    return signed
