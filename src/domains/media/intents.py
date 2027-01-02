"""Admission and retry identity. All writers lock show, editor, target, then revision."""

import hashlib
import json
import re
from dataclasses import asdict
from datetime import timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from domains.content.commands import Editor, OrganizationEditor
from domains.content.services import Target, lock_link_target

from .models import (
    SHA,
    Access,
    AssetVersion,
    Kind,
    MediaAsset,
    MediaAudit,
    Product,
    Role,
    State,
    StorageLocation,
    UploadIntent,
)
from .ports import Conflict, Reference, Storage, Ticket, Upload

# Platform scope stays distinct from each creator show's immutable storage partition.
PLATFORM = uuid5(NAMESPACE_URL, "urn:90nutmegs:catalogue:platform")
ACTIVE = (State.PENDING, State.ISSUING, State.UNKNOWN, State.ISSUED)
TTL = timedelta(minutes=5)
MIB = 1024 * 1024
LIMITS = {
    Kind.AUDIO: (Product.OBJECT, 100 * MIB, {"audio/mpeg", "audio/mp4", "audio/wav"}),
    Kind.VIDEO: (Product.VIDEO, 1024 * MIB, {"video/mp4", "video/webm"}),
    Kind.IMAGE: (Product.IMAGE, 8 * MIB, {"image/png", "image/jpeg", "image/webp"}),
    Kind.DOCUMENT: (Product.OBJECT, 8 * MIB, {"text/vtt", "application/json"}),
}
ROLES = {
    Kind.AUDIO: {Role.MASTER, Role.RENDITION, Role.PREVIEW},
    Kind.VIDEO: {Role.MASTER, Role.RENDITION, Role.PREVIEW},
    Kind.IMAGE: {Role.MASTER, Role.ARTWORK},
    Kind.DOCUMENT: {Role.CAPTION, Role.WAVEFORM, Role.TRANSCRIPT},
}


def _validate(spec: Upload, key: UUID) -> Product:
    if (
        not isinstance(key, UUID)
        or not key.int
        or spec.kind not in LIMITS
        or spec.role not in ROLES[spec.kind]
        or spec.access not in Access.values
        or not isinstance(spec.sha256, str)
        or not re.fullmatch(SHA, spec.sha256)
        or (spec.replace_id is None) != (spec.expected_revision is None)
        or (spec.expected_revision is not None and type(spec.expected_revision) is not int)
    ):
        raise ValidationError("Invalid upload specification.")
    product, maximum, allowed = LIMITS[spec.kind]
    if (
        type(spec.size) is not int
        or not 0 < spec.size <= maximum
        or spec.content_type not in allowed
    ):
        raise ValidationError("Unsupported type or size.")
    if spec.role in {Role.RENDITION, Role.PREVIEW, Role.WAVEFORM} and not spec.source_id:
        raise ValidationError("A derivative requires a parent revision.")
    if spec.role == Role.MASTER and spec.source_id:
        raise ValidationError("Master cannot be a derivative.")
    if spec.role == Role.TRANSCRIPT and (
        spec.content_type != "application/json"
        or spec.access != Access.PRIVATE
        or not spec.source_id
    ):
        raise ValidationError("Text artifacts require a private derivative.")
    if spec.role == Role.CAPTION and spec.content_type != "text/vtt":
        raise ValidationError("Invalid caption format.")
    if spec.role == Role.WAVEFORM and spec.content_type != "application/json":
        raise ValidationError("Invalid waveform format.")
    if spec.kind == Kind.IMAGE and spec.role == Role.MASTER:
        return Product.OBJECT
    return product


def scope(target: Target, editor: Editor | None = None) -> dict:
    # The immutable media partition follows the show across audited organization transfers.
    return {
        "tenant_id": target.show_id if isinstance(editor, OrganizationEditor) else PLATFORM,
        "show_id": target.show_id,
        "episode_id": target.object_id if target.kind == "episode" else None,
    }


def audit(version: AssetVersion, action: str, actor: UUID | None) -> None:
    MediaAudit.objects.create(version=version, state=version.state, actor_id=actor, action=action)


def change(version: AssetVersion, state: State, action: str, actor: UUID | None = None) -> None:
    version.state = state
    version.changed_at = timezone.now()
    version.save(update_fields=["state", "changed_at"])
    audit(version, action, actor)
    if state not in ACTIVE:
        version.notices.filter(handled_at=None).update(handled_at=version.changed_at)


def _asset(target: Target, spec: Upload, editor: Editor) -> tuple[MediaAsset, int]:
    owner = scope(target, editor)
    if spec.source_id:
        source = (
            AssetVersion.objects.select_for_update(of=("self",))
            .select_related("asset")
            .filter(
                pk=spec.source_id, state=State.READY, asset__in=MediaAsset.objects.filter(**owner)
            )
            .first()
        )
        if not source or (source.asset.access != spec.access and spec.access != Access.PRIVATE):
            raise PermissionDenied
    attributes = dict(owner, kind=spec.kind, access=spec.access, source_id=spec.source_id)
    if spec.replace_id is None:
        return MediaAsset.objects.create(**attributes), 1
    asset = MediaAsset.objects.select_for_update().filter(pk=spec.replace_id, **attributes).first()
    if not asset:
        raise PermissionDenied
    previous = asset.versions.select_for_update().latest("revision")
    if previous.revision != spec.expected_revision or previous.intent.role != spec.role:
        raise Conflict("stale_revision")
    if previous.state in ACTIVE:
        raise Conflict("upload_in_progress")
    return asset, previous.revision + 1


@transaction.atomic
def reserve(
    editor: Editor, target: Target, spec: Upload, *, key: UUID, store: Storage
) -> UploadIntent:
    actor = lock_link_target(target, editor, media=True)
    product = _validate(spec, key)
    if not re.fullmatch(r"[a-z0-9-]{1,64}", store.namespace):
        raise ValidationError("Missing storage namespace.")
    digest = hashlib.sha256(
        json.dumps(
            [asdict(target), asdict(spec), store.namespace], default=str, sort_keys=True
        ).encode()
    ).hexdigest()
    previous = UploadIntent.objects.filter(actor_id=actor, retry_key=key).first()
    if previous:
        if previous.fingerprint != digest:
            raise Conflict("retry_conflict")
        return previous
    now = timezone.now()
    active = UploadIntent.objects.filter(
        version__asset__show_id=target.show_id, version__state__in=ACTIVE, expires_at__gt=now
    ).aggregate(total=Sum("expected_bytes"), count=Count("id"))
    if active["count"] >= 8 or (active["total"] or 0) + spec.size > 2048 * MIB:
        raise Conflict("ingress_quota")
    asset, number = _asset(target, spec, editor)
    version = AssetVersion.objects.create(asset=asset, revision=number)
    location = StorageLocation(version=version, product=product, namespace=store.namespace)
    if product == Product.OBJECT:
        location.resource = f"originals/{asset.tenant_id}/{location.pk}"
    location.save(force_insert=True)
    intent = UploadIntent.objects.create(
        actor_id=actor,
        retry_key=key,
        target_version=target.version,
        fingerprint=digest,
        version=version,
        role=spec.role,
        content_type=spec.content_type,
        expected_bytes=spec.size,
        expected_sha256=spec.sha256,
        created_at=now,
        expires_at=now + TTL,
    )
    audit(version, "reserved", actor)
    return intent


def locked(
    editor: Editor, target: Target, intent_id: UUID, store: Storage
) -> tuple[AssetVersion, UUID]:
    actor = lock_link_target(target, editor, media=True)
    row = (
        AssetVersion.objects.select_related("asset", "intent", "location")
        .select_for_update(of=("self",))
        .filter(
            intent__pk=intent_id,
            intent__actor_id=actor,
            intent__target_version=target.version,
            location__namespace=store.namespace,
            asset__in=MediaAsset.objects.filter(**scope(target, editor)),
        )
        .first()
    )
    if row is None:
        raise PermissionDenied
    return row, actor


def ticket(version: AssetVersion) -> Ticket:
    intent, location = version.intent, version.location
    return Ticket(
        intent.pk,
        Reference(version.asset.tenant_id, version.asset_id, version.revision, location.pk),
        location.namespace,
        Product(location.product),
        location.resource,
        intent.content_type,
        intent.expected_bytes,
        intent.created_at,
        intent.expires_at,
    )
