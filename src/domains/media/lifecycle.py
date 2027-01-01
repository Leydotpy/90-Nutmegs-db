"""Collect authenticated notifications, reconcile ambiguous attempts and retire exact revisions."""

from datetime import timedelta
from typing import Protocol
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from domains.content.commands import Editor
from domains.content.services import Target, lock_retirement

from .intents import ACTIVE, PLATFORM, change, locked, scope, ticket
from .models import AssetVersion, MediaAsset, Notification, Product, Registration, Removal, State
from .ports import Conflict, Mismatch, Storage, Unavailable
from .services import TIMEOUT, bind, expire, finalise, outside_transaction, retire

RECLAIM = timedelta(seconds=30)


class Verifier(Protocol):
    namespace: str

    def verify(self, body: bytes, header: str) -> tuple[UUID, str, str]: ...


def notify_stream(verifier: Verifier, body: bytes, header: str) -> bool:
    """Callbacks only request reinspection. A replay cannot register bytes."""
    creator, resource, digest = verifier.verify(body, header)
    with transaction.atomic():
        version = (
            AssetVersion.objects.select_for_update(of=("self",))
            .filter(
                intent__pk=creator,
                asset__tenant_id=PLATFORM,
                location__namespace=verifier.namespace,
                location__product=Product.VIDEO,
                location__resource=resource,
            )
            .first()
        )
        if not version:
            raise PermissionDenied
        if expire(version) or version.state != State.ISSUED:
            return False
        _, created = Notification.objects.get_or_create(version=version, digest=digest)
        return created


def reconcile(editor: Editor, target: Target, intent_id: UUID, store: Storage) -> AssetVersion:
    outside_transaction()
    started = timezone.now()
    with transaction.atomic():
        version, actor = locked(editor, target, intent_id, store)
        if expire(version) or version.state not in ACTIVE:
            return version
        if version.state == State.ISSUING and version.changed_at + RECLAIM > started:
            raise Conflict("issuance_pending")
        request = ticket(version)

    if version.state in (State.UNKNOWN, State.ISSUING):
        resource = store.locate(request, timeout=TIMEOUT)
        with transaction.atomic():
            version, actor = locked(editor, target, intent_id, store)
            if expire(version) or version.state not in (State.UNKNOWN, State.ISSUING):
                return version
            if resource is None:
                return version
            try:
                bind(version, resource)
            except Mismatch:
                retire(version, State.QUARANTINED, "foreign_allocation", actor)
                return version
            change(version, State.ISSUED, "allocation_found", actor)

    if version.state == State.ISSUED:
        version = finalise(editor, target, intent_id, store)
    if version.state not in ACTIVE:
        version.notices.filter(handled_at=None, received_at__lte=started).update(
            handled_at=timezone.now()
        )
    return version


@transaction.atomic
def withdraw(editor: Editor, target: Target, version_id: UUID) -> AssetVersion:
    actor = lock_retirement(target, editor)
    version = (
        AssetVersion.objects.select_for_update()
        .filter(pk=version_id, asset__in=MediaAsset.objects.filter(**scope(target)))
        .first()
    )
    if version is None:
        raise PermissionDenied
    if version.state == State.ISSUING:
        raise Conflict("issuance_pending")
    if version.state in (*ACTIVE, State.READY):
        retire(version, State.WITHDRAWN, "withdrawn", actor)
    return version


@transaction.atomic
def expire_batch() -> int:
    """One bounded maintenance pass, safe for competing schedulers."""
    pending = list(
        AssetVersion.objects.select_for_update(skip_locked=True, of=("self",))
        .select_related("intent")
        .filter(state__in=ACTIVE, intent__expires_at__lte=timezone.now())
        .order_by("intent__expires_at", "pk")[:100]
    )
    return sum(expire(v) for v in pending)


def cleanup(store: Storage, removal_id: UUID) -> bool:
    """Internal only. An uncertain deletion reuses the same durable removal ID."""
    outside_transaction()
    with transaction.atomic():
        row = (
            AssetVersion.objects.select_for_update(of=("self",))
            .select_related("asset", "location", "removal", "intent")
            .filter(removal__pk=removal_id, location__namespace=store.namespace)
            .first()
        )
        if not row:
            raise PermissionDenied
        if row.state == State.DELETED:
            return True
        now = timezone.now()
        if row.hold or row.removal.not_before > now:
            return False
        if row.state == State.DELETING:
            if row.changed_at + RECLAIM > now:
                return False
        elif row.state not in {State.WITHDRAWN, State.QUARANTINED, State.EXPIRED}:
            return False
        if AssetVersion.objects.filter(asset__source=row).exclude(state=State.DELETED).exists():
            return False
        change(row, State.DELETING, "removal_attempt")
        request = ticket(row)
        generation = (
            Registration.objects.filter(version=row).values_list("generation", flat=True).first()
        )
    try:
        if store.remove(request, generation, removal_id, timeout=TIMEOUT) is not True:
            return False
    except (Unavailable, OSError):
        return False

    with transaction.atomic():
        current = AssetVersion.objects.select_for_update().get(pk=row.pk)
        if current.state == State.DELETED:
            return True
        if current.state != State.DELETING or current.hold or ticket(current) != request:
            raise Conflict("removal_changed")
        Removal.objects.filter(pk=removal_id, version=current).update(confirmed_at=timezone.now())
        change(current, State.DELETED, "removal_confirmed")
        return True


def maintain(store: Storage) -> tuple[int, int]:
    """Bounded worker entry point. Filter held and referenced objects before taking a page."""
    outside_transaction()
    expired = expire_batch()
    now = timezone.now()
    children = AssetVersion.objects.filter(asset__source_id=OuterRef("version_id")).exclude(
        state=State.DELETED
    )
    due = list(
        Removal.objects.filter(
            ~Exists(children),
            ~Q(version__state=State.DELETING) | Q(version__changed_at__lte=now - RECLAIM),
            confirmed_at=None,
            not_before__lte=now,
            version__hold=False,
            version__location__namespace=store.namespace,
        )
        .order_by("version__changed_at", "pk")
        .values_list("pk", flat=True)[:10]
    )
    return expired, sum(cleanup(store, key) for key in due)
