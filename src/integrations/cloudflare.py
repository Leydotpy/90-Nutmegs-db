"""Pinned Python provider boundary. Production requires independent storage controls."""

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.utils import timezone
from pycflare.media import ImagesClient, ImagesURLBuilder, StreamClient, StreamWebhookVerifier
from pycflare.media.stream import BASIC_UPLOAD_MAX_BYTES
from pycflare.storage import R2Client

from domains.media.delivery import PublicCopy, PublicVariant
from domains.media.models import Product, Role
from domains.media.ports import Allocation, Evidence, Mismatch, Ticket, Transfer, Unavailable
from domains.media.services import OPAQUE, TIMEOUT, outside_transaction, trusted_url


class Safeguards(Protocol):
    """Independent controls still requiring DJ-24 qualification. No default implementation."""

    def admit(self, request: Ticket) -> bool:
        """Enforce private, scoped write-once ingress, quota, type, size and hard expiry."""
        ...

    def locate(self, request: Ticket) -> str | None:
        """Reconcile an ambiguous allocation using the immutable intent and owner."""
        ...

    def attest(self, request: Ticket) -> Evidence | None:
        """Return actual byte count, detected format, safety and trusted SHA-256 of sealed bytes."""
        ...

    def fenced(self, request: Ticket, generation: str | None, removal_id: UUID) -> bool:
        """Confirm exclusive deletion of the exact generation with grants revoked."""
        ...

    def absent(self, request: Ticket, removal_id: UUID) -> bool:
        """Verify removal across the provider and replicas."""
        ...


# Bound caller time and outstanding calls, including late responses. Never retry an
# ambiguous POST. Reconcile the original creator and request after a timeout.
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="storage")
_slots = BoundedSemaphore(4)


def _call[T](timeout: float, operation: Callable[[], T]) -> T:
    outside_transaction()
    if not 0 < timeout <= TIMEOUT or not _slots.acquire(blocking=False):
        raise Unavailable("Storage busy or deadline invalid.")
    try:
        task = _pool.submit(operation)
    except RuntimeError:
        _slots.release()
        raise Unavailable("Storage unavailable.") from None
    task.add_done_callback(lambda _: _slots.release())
    try:
        return task.result(timeout=timeout)
    except Mismatch:
        raise
    except Exception:
        # Provider exceptions may contain credentials or response bodies.
        raise Unavailable("Storage operation unavailable.") from None


class Cloudflare:
    def __init__(
        self,
        namespace: str,
        objects: R2Client,
        images: ImagesClient,
        videos: StreamClient,
        controls: Safeguards,
    ) -> None:
        settings = objects.settings
        if (
            settings.public_base_url
            or settings.endpoint_url
            or settings.account_id != images.account_id
            or settings.account_id != videos.account_id
        ):
            raise ValueError("Require a private, single-account storage binding.")
        self.namespace = namespace
        self.objects = objects
        self.images = images
        self.videos = videos
        self.controls = controls

    def origin(self, product: Product) -> str:
        return {
            Product.OBJECT: f"{self.objects.settings.account_id}.r2.cloudflarestorage.com",
            Product.IMAGE: "upload.imagedelivery.net",
            Product.VIDEO: "upload.videodelivery.net",
        }[product]

    def _scope(self, request: Ticket) -> None:
        if request.namespace != self.namespace:
            raise Mismatch
        if request.product == Product.OBJECT:
            key = f"originals/{request.ref.tenant_id}/{request.ref.object_id}"
            if request.resource != key:
                raise Mismatch

    def issue(self, ticket: Ticket, *, timeout: float) -> Allocation:
        self._scope(ticket)
        return _call(timeout, lambda: self._allocate(ticket))

    def _allocate(self, request: Ticket) -> Allocation:
        if self.controls.admit(request) is not True:
            raise Unavailable("Ingress limits unavailable.")
        creator = str(request.id)
        expires = request.expires_at
        remaining = int((expires - timezone.now()).total_seconds()) - 1
        if not 0 < remaining < 300:
            raise Mismatch
        if request.product == Product.OBJECT:
            if not request.resource:
                raise Mismatch
            resource = request.resource
            signed = self.objects.presign_put(
                resource, expires_in=remaining, content_type=request.content_type
            )
            url, method, expires = signed.url, "PUT", signed.expires_at
            if urlsplit(url).path != f"/{self.objects.settings.bucket_name}/{resource}":
                raise Mismatch
        elif request.product == Product.IMAGE:
            image = self.images.create_direct_upload(
                creator=creator, expiry=expires, require_signed_urls=True
            )
            resource, url, method = image.image_id, image.upload_url, "POST"
        elif request.size >= BASIC_UPLOAD_MAX_BYTES:
            session = self.videos.create_tus_upload(
                upload_length=request.size,
                direct_user=True,
                creator=creator,
                metadata={
                    "requiresignedurls": None,
                    "maxdurationseconds": "14400",
                    "expiry": expires.isoformat(),
                },
            )
            if not session.direct_user or session.upload_length != request.size:
                raise Mismatch
            resource, url, method = session.video_id, session.upload_url, "TUS"
        else:
            video = self.videos.create_direct_upload(
                max_duration_seconds=14400,
                creator=creator,
                expiry=expires,
                require_signed_urls=True,
            )
            resource, url, method = video.video_id, video.upload_url, "POST"
        if not trusted_url(url, self.origin(request.product)) or expires > request.expires_at:
            raise Mismatch
        return Allocation(request.ref, resource, Transfer(request.id, method, expires, url))

    def locate(self, ticket: Ticket, *, timeout: float) -> str | None:
        self._scope(ticket)
        return _call(timeout, lambda: self.controls.locate(ticket))

    def inspect(self, ticket: Ticket, *, timeout: float) -> Evidence | None:
        self._scope(ticket)
        return _call(timeout, lambda: self._inspect(ticket))

    def _inspect(self, request: Ticket) -> Evidence | None:
        resource = request.resource
        if not resource:
            raise Mismatch
        if request.product == Product.OBJECT:
            head = self.objects.head(resource)
            if head is None:
                return None
            if head.key != resource or head.size != request.size:
                raise Mismatch
            # ETag and uploader metadata are not independent evidence.
        else:
            image = request.product == Product.IMAGE
            status = self.images.get(resource) if image else self.videos.get(resource)
            if (
                not isinstance(status, dict)
                or status.get("id" if image else "uid") != resource
                or status.get("creator") != str(request.id)
                or status.get("requireSignedURLs") is not True
            ):
                raise Mismatch
            if image and status.get("draft") is not False:
                return None
            if not image and status.get("readyToStream") is not True:
                return None
        return self.controls.attest(request)

    def remove(
        self, ticket: Ticket, generation: str | None, request_id: UUID, *, timeout: float
    ) -> bool:
        self._scope(ticket)

        def delete() -> bool:
            if self.controls.fenced(ticket, generation, request_id) is not True:
                raise Unavailable("Deletion fence unavailable.")
            if self.controls.absent(ticket, request_id) is True:
                return True
            if not ticket.resource:
                return False
            if ticket.product == Product.OBJECT:
                self.objects.delete(ticket.resource)
            elif ticket.product == Product.IMAGE:
                self.images.delete(ticket.resource)
            else:
                self.videos.delete(ticket.resource)
            return self.controls.absent(ticket, request_id)

        return _call(timeout, delete)


class StreamCallbacks:
    """Bind one provider account to one verifier in trusted server configuration."""

    def __init__(self, namespace: str, secret: bytes) -> None:
        if not secret:
            raise ValueError("A webhook secret is required.")
        self.namespace = namespace
        self.verifier = StreamWebhookVerifier(secret)

    def verify(self, body: bytes, header: str) -> tuple[UUID, str, str]:
        if len(body) > 65536 or len(header) > 1024 or not header.isascii():
            raise PermissionDenied
        try:
            if not self.verifier.verify(body, header):
                raise PermissionDenied
            event = json.loads(body)
            creator = UUID(event["creator"])
            resource = event["uid"]
            if not isinstance(resource, str) or not 1 <= len(resource) <= 128:
                raise PermissionDenied
        except KeyError, AttributeError, ValueError, TypeError, RecursionError:
            raise PermissionDenied from None
        return creator, resource, hashlib.sha256(body).hexdigest()


class PublicObjects:
    """Resolve only a separately promoted object on the configured public R2 domain."""

    def __init__(self, client: R2Client, approved: Callable[[PublicVariant], bool]) -> None:
        base = client.settings.public_base_url
        host = urlsplit(base).hostname if base else None
        if (
            not base
            or not host
            or not trusted_url(base.rstrip("/") + "/check", host)
            or base.rstrip("/") != f"https://{host}"
            or host.endswith(".cloudflarestorage.com")
        ):
            raise ValueError("A public custom domain is required.")
        self.origin = host
        self.client = client
        self.approved = approved

    def resolve(self, variant: PublicVariant, *, timeout: float) -> PublicCopy:
        if (
            variant.role == Role.ARTWORK
            or _call(timeout, lambda: self.approved(variant)) is not True
        ):
            raise PermissionDenied
        url = self.client.url(f"published/{variant.variant_id}")
        return PublicCopy(variant, url)


class PublicArtwork:
    """Resolve a named public copy, never an upload or private image identifier."""

    origin = "imagedelivery.net"

    def __init__(self, account_hash: str, lookup: Callable[[PublicVariant], str | None]) -> None:
        self.account_hash = account_hash
        self.lookup = lookup

    def resolve(self, variant: PublicVariant, *, timeout: float) -> PublicCopy:
        if variant.role != Role.ARTWORK:
            raise PermissionDenied
        image_id = _call(timeout, lambda: self.lookup(variant))
        if not image_id or not OPAQUE.fullmatch(image_id):
            raise PermissionDenied
        url = ImagesURLBuilder.delivery(self.account_hash, image_id, "cover")
        return PublicCopy(variant, url)
