"""Private direct ingress. Never hold an application transaction over a provider call."""

import re
from dataclasses import asdict
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from domains.content.commands import Editor
from domains.content.services import Target

from .intents import ACTIVE, change, locked, ticket
from .models import (
    AssetVersion,
    MediaVariant,
    Product,
    Registration,
    Removal,
    State,
)
from .ports import Allocation, Conflict, Evidence, Mismatch, Storage, Ticket, Transfer, Unavailable

TIMEOUT = 2.0
GRACE = timedelta(hours=24)
OPAQUE = re.compile(r"[a-zA-Z0-9_-]{1,128}")
CONTAINERS = {
    "audio/mpeg": "mp3",
    "audio/mp4": "mp4",
    "audio/wav": "wav",
    "video/mp4": "mp4",
    "video/webm": "webm",
    "image/jpeg": "jpeg",
    "image/png": "png",
    "image/webp": "webp",
    "text/vtt": "vtt",
    "application/json": "json",
}


def outside_transaction() -> None:
    if connection.in_atomic_block:
        raise transaction.TransactionManagementError("Run storage operations after commit.")


def retire(version: AssetVersion, state: State, reason: str, actor: UUID | None = None) -> None:
    change(version, state, reason, actor)
    Removal.objects.get_or_create(
        version=version,
        defaults={"not_before": max(version.intent.expires_at, timezone.now()) + GRACE},
    )


def expire(version: AssetVersion) -> bool:
    if version.state in ACTIVE and timezone.now() >= version.intent.expires_at:
        retire(version, State.EXPIRED, "expired")
        return True
    return False


def trusted_url(value: str, origin: str) -> bool:
    if (
        not value.isascii()
        or len(value) > 8192
        or any(ord(ch) <= 32 or ord(ch) == 127 for ch in value)
    ):
        return False
    try:
        url = urlsplit(value)
        return (
            url.scheme == "https"
            and url.netloc == origin
            and url.hostname == origin
            and url.username is None
            and not url.fragment
            and bool(url.path.strip("/"))
            and "\\" not in value
            and not origin.endswith((".r2.dev", "."))
            and origin != "r2.dev"
        )
    except ValueError:
        return False


def bind(version: AssetVersion, resource: str) -> None:
    location = version.location
    if location.resource is not None:
        if resource != location.resource:
            raise Mismatch
    else:
        if not OPAQUE.fullmatch(resource):
            raise Mismatch
        location.resource = resource
        try:
            with transaction.atomic():
                location.save(update_fields=["resource"])
        except IntegrityError as exc:
            if getattr(exc.__cause__, "sqlstate", None) == "23505":
                raise Mismatch from None
            raise


def _check_grant(store: Storage, request: Ticket, reply: Allocation) -> None:
    transfer = reply.transfer
    methods = {Product.OBJECT: {"PUT"}, Product.IMAGE: {"POST"}, Product.VIDEO: {"POST", "TUS"}}
    if (
        reply.ref != request.ref
        or transfer.intent_id != request.id
        or transfer.method not in methods[request.product]
        or timezone.is_naive(transfer.expires_at)
        or not timezone.now() < transfer.expires_at <= request.expires_at
        or not trusted_url(transfer.url, store.origin(request.product))
    ):
        raise Mismatch


def issue(editor: Editor, target: Target, intent_id: UUID, store: Storage) -> Transfer | None:
    """A repeated call reports existing state without reissuing a one-use bearer."""
    outside_transaction()
    with transaction.atomic():
        version, actor = locked(editor, target, intent_id, store)
        if expire(version) or version.state in (State.ISSUED, State.READY):
            return None
        if version.state != State.PENDING:
            raise Conflict("reconcile_first")
        change(version, State.ISSUING, "allocating", actor)
        request = ticket(version)

    try:
        reply = store.issue(request, timeout=TIMEOUT)
        with transaction.atomic():
            version, actor = locked(editor, target, intent_id, store)
            if expire(version):
                return None
            if version.state != State.ISSUING:
                raise Conflict("allocation_changed")
            _check_grant(store, request, reply)
            bind(version, reply.resource)
            change(version, State.ISSUED, "allocated", actor)
            return reply.transfer
    except (Mismatch, PermissionDenied, Unavailable, OSError) as exc:
        with transaction.atomic():
            current = AssetVersion.objects.select_for_update().get(pk=version.pk)
            if current.state == State.ISSUING:
                if isinstance(exc, Mismatch):
                    retire(current, State.QUARANTINED, "invalid_allocation")
                else:
                    change(current, State.UNKNOWN, "reconcile_allocation")
        if isinstance(exc, PermissionDenied):
            raise
        raise Unavailable("Allocation requires reconciliation.") from None


def _verify(request: Ticket, expected: str, result: Evidence) -> None:
    media = result.media
    if (
        result.ref != request.ref
        or result.resource != request.resource
        or not result.evidence_id.int
        or not OPAQUE.fullmatch(result.generation)
        or result.clean is not True
        or result.private is not True
        or timezone.is_naive(result.uploaded_at)
        or not request.created_at <= result.uploaded_at <= timezone.now() < request.expires_at
        or result.sha256 != expected
        or type(result.size) is not int
        or result.size != request.size
        or result.detected_type != request.content_type
        or media.container != CONTAINERS[request.content_type]
        or not re.fullmatch(r"[a-zA-Z0-9._-]{0,32}", media.codec)
        or not re.fullmatch(r"[a-zA-Z0-9-]{0,32}", media.language)
    ):
        raise Mismatch
    for number in (
        media.bitrate_kbps,
        media.sample_rate_hz,
        media.width,
        media.height,
        media.duration_ms,
    ):
        if number is not None and (type(number) is not int or not 0 < number <= 2**31 - 1):
            raise Mismatch
    if request.content_type.startswith(("audio/", "video/")):
        if not media.codec or not media.duration_ms or media.duration_ms > 14_400_000:
            raise Mismatch
    if request.content_type.startswith(("image/", "video/")):
        if not media.width or not media.height or media.width * media.height > 64_000_000:
            raise Mismatch


def _register(version: AssetVersion, actor: UUID, result: Evidence) -> None:
    record = Registration.objects.create(
        version=version,
        generation=result.generation,
        evidence_id=result.evidence_id,
        sha256=result.sha256,
        size=result.size,
        detected_type=result.detected_type,
        verified_at=timezone.now(),
    )
    MediaVariant.objects.create(
        registration=record,
        role=version.intent.role,
        profile="verified-ingress-v1",
        **asdict(result.media),
    )
    change(version, State.READY, "verified", actor)


def finalise(editor: Editor, target: Target, intent_id: UUID, store: Storage) -> AssetVersion:
    """Fetch independent evidence outside the write and reauthorize before accepting it."""
    outside_transaction()
    with transaction.atomic():
        version, actor = locked(editor, target, intent_id, store)
        if expire(version) or version.state not in ACTIVE:
            return version
        if version.state != State.ISSUED:
            raise Conflict("upload_not_issued")
        request = ticket(version)

    mismatch = False
    try:
        result = store.inspect(request, timeout=TIMEOUT)
    except Mismatch:
        result = None
        mismatch = True
    except Unavailable, OSError:
        raise Unavailable("Storage inspection unavailable.") from None

    with transaction.atomic():
        version, actor = locked(editor, target, intent_id, store)
        if expire(version) or version.state != State.ISSUED:
            return version
        if ticket(version) != request:
            raise Conflict("allocation_changed")
        if result is not None:
            try:
                _verify(request, version.intent.expected_sha256, result)
            except Mismatch:
                mismatch = True
        if mismatch:
            retire(version, State.QUARANTINED, "evidence_mismatch", actor)
        elif result is not None:
            parent = version.asset.source_id
            if (
                parent
                and not AssetVersion.objects.select_for_update()
                .filter(pk=parent, state=State.READY)
                .exists()
            ):
                retire(version, State.QUARANTINED, "withdrawn_parent", actor)
                return version
            try:
                with transaction.atomic():
                    _register(version, actor, result)
            except IntegrityError as exc:
                if getattr(exc.__cause__, "sqlstate", None) != "23505":
                    raise
                retire(version, State.QUARANTINED, "reused_evidence", actor)
        return version
