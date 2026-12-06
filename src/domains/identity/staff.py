"""Platform staff authority. The issuer supplies checked proof from the current request."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from config.telemetry import correlation_id

from .account_state import verified_owner
from .models import (
    StaffAccessRequest,
    StaffAppointment,
    StaffAudit,
    StaffBootstrap,
    StaffRole,
    User,
)


class Capability(StrEnum):
    ENTER = "enter_staff"
    AUDIT = "read_staff_audit"
    GRANT = "grant_staff"
    REVOKE = "revoke_staff"
    EMERGENCY = "emergency_staff"
    BILLING = "staff_billing"
    EXPORT = "staff_export"
    MODERATE = "staff_moderation"
    DESTRUCTIVE = "staff_destructive"


PREFIX = "90nutmegs.staff."
MFA_MAX_AGE = timedelta(minutes=5)
INCIDENT_TENURE = timedelta(minutes=15)
ROLE_CAPABILITIES: dict[str, set[Capability]] = {
    StaffRole.SECURITY: {Capability.GRANT, Capability.REVOKE},
    StaffRole.AUDIT: {Capability.AUDIT},
    StaffRole.BILLING: {Capability.BILLING},
    StaffRole.EXPORT: {Capability.EXPORT},
    StaffRole.MODERATION: {Capability.MODERATE},
    StaffRole.OPERATIONS: {Capability.DESTRUCTIVE},
    StaffRole.RECOVERY: {Capability.EMERGENCY},
    StaffRole.RESPONDER: {Capability.AUDIT, Capability.REVOKE},
}


class IdempotencyConflict(Exception):
    """The same retry key was already bound to a different intent."""


class StaffConflict(Exception):
    """An already completed or superseded change requires a new decision."""


@dataclass(frozen=True)
class StaffProof:
    user_id: UUID
    appointment_id: UUID
    factor_id: int
    proved_at: datetime
    expires_at: datetime
    proof_id: int | None = None  # Only a provider grant can authorize a write.


def reviewed_factor(user_id: UUID, factor_id: int) -> bool:
    if not apps.is_installed("allauth.mfa"):
        return False
    return (
        apps.get_model("mfa", "Authenticator")
        .objects.filter(pk=factor_id, user_id=user_id, type__in=("webauthn", "totp"))
        .exists()
    )


def appointment(user_id: UUID) -> StaffAppointment | None:
    return (
        StaffAppointment.objects.select_related("user")
        .filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=timezone.now()),
            user_id=user_id,
            user__is_active=True,
            user__is_staff=True,
            user__is_superuser=False,
            starts_at__lte=timezone.now(),
        )
        .first()
    )


def require_capability(proof: StaffProof, capability: Capability) -> None:
    current = appointment(proof.user_id)
    now = timezone.now()
    if (
        current is None
        or current.pk != proof.appointment_id
        or current.factor_id != proof.factor_id
        or not current.starts_at
        <= proof.proved_at
        <= now
        < min(proof.expires_at, proof.proved_at + MFA_MAX_AGE)
        or verified_owner(current.user.email) != current.user
        or not reviewed_factor(proof.user_id, proof.factor_id)
    ):
        raise PermissionDenied
    capabilities = ROLE_CAPABILITIES.get(current.role)
    if capabilities is None or (capability != Capability.ENTER and capability not in capabilities):
        raise PermissionDenied
    if not current.user.groups.filter(
        name=PREFIX + current.role,
        permissions__content_type__app_label="identity",
        permissions__content_type__model="staffappointment",
        permissions__codename=capability,
    ).exists():
        raise PermissionDenied


def _write_authority(
    proof: StaffProof, capability: Capability, load_live_proof: Callable[[int], StaffProof | None]
) -> None:
    if proof.proof_id is None or load_live_proof(proof.proof_id) != proof:
        raise PermissionDenied
    require_capability(proof, capability)


def _subject_revision(uid: UUID) -> int:
    return (
        StaffAudit.objects.filter(
            subject_id=uid,
            action__in=(
                "bootstrap",
                "appointed",
                "deprovisioned",
                "emergency_activated",
                "emergency_expired",
            ),
        )
        .order_by("-pk")
        .values_list("pk", flat=True)
        .first()
        or 0
    )


def _accounts(*ids: UUID) -> dict[UUID, User]:
    return {u.pk: u for u in User.objects.select_for_update().filter(pk__in=ids).order_by("pk")}


def _candidate(owner: User | None, factor_id: int) -> None:
    if (
        not owner
        or owner.is_superuser
        or verified_owner(owner.email) != owner
        or not reviewed_factor(owner.pk, factor_id)
    ):
        raise PermissionDenied


def _audit(
    action: str,
    actor: UUID | None,
    subject: UUID,
    ticket: UUID,
    *,
    role: str = "",
    request_id: UUID | None = None,
    idempotency_key: UUID | None = None,
) -> None:
    StaffAudit.objects.create(
        actor_id=actor,
        subject_id=subject,
        action=action,
        role=role,
        ticket=ticket,
        request_id=request_id,
        idempotency_key=idempotency_key,
        correlation_id=UUID(correlation_id.get() or str(uuid4())),
    )


def _retire(owner: User) -> None:
    StaffAppointment.objects.filter(user=owner).delete()
    managed = owner.groups.filter(name__in=[PREFIX + role for role in StaffRole])
    owner.groups.remove(*managed)
    User.objects.filter(pk=owner.pk).update(is_staff=False)


def _appoint(owner: User, role: StaffRole, factor_id: int, ticket: UUID) -> StaffAppointment:
    group = Group.objects.get(name=PREFIX + role)
    _retire(owner)
    start = timezone.now()
    current = StaffAppointment.objects.create(
        user=owner,
        role=role,
        factor_id=factor_id,
        ticket=ticket,
        starts_at=start,
        ends_at=start + INCIDENT_TENURE if role == StaffRole.RESPONDER else None,
    )
    owner.groups.add(group)
    User.objects.filter(pk=owner.pk).update(is_staff=True)
    return current


@transaction.atomic
def bootstrap_custodians(first: tuple[UUID, int], second: tuple[UUID, int], ticket: UUID) -> None:
    """Offline first-install ceremony. There is no HTTP route to this function."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended('identity.staff.bootstrap', 0))"
        )
    if first[0] == second[0] or StaffBootstrap.objects.exists():
        raise StaffConflict
    if Group.objects.filter(name__in=[PREFIX + role for role in StaffRole]).exists():
        raise StaffConflict
    StaffBootstrap.objects.create(pk=1)
    for role, capabilities in ROLE_CAPABILITIES.items():
        allowed = capabilities | {Capability.ENTER}
        permissions = list(
            Permission.objects.filter(
                content_type__app_label="identity",
                content_type__model="staffappointment",
                codename__in=allowed,
            )
        )
        if len(permissions) != len(allowed):
            raise StaffConflict
        Group.objects.create(name=PREFIX + role).permissions.set(permissions)
    users = _accounts(first[0], second[0])
    for uid, factor_id in (first, second):
        _candidate(users.get(uid), factor_id)
        _appoint(users[uid], StaffRole.SECURITY, factor_id, ticket)
        _audit("bootstrap", None, uid, ticket, role=StaffRole.SECURITY)


@transaction.atomic
def propose(
    proof: StaffProof,
    subject_id: UUID,
    role: StaffRole,
    factor_id: int,
    ticket: UUID,
    key: UUID,
    load_live_proof: Callable[[int], StaffProof | None],
) -> StaffAccessRequest:
    users = _accounts(proof.user_id, subject_id)
    capability = Capability.EMERGENCY if role == StaffRole.RESPONDER else Capability.GRANT
    _write_authority(proof, capability, load_live_proof)
    if subject_id == proof.user_id or proof.proof_id is None:
        raise PermissionDenied
    proposals = StaffAccessRequest.objects.filter(requester_id=proof.user_id, idempotency_key=key)
    previous = (
        proposals.filter(role=StaffRole.RESPONDER)
        if role == StaffRole.RESPONDER
        else proposals.exclude(role=StaffRole.RESPONDER)
    ).first()
    if previous:
        if (previous.subject_id, previous.role, previous.factor_id, previous.ticket) != (
            subject_id,
            role,
            factor_id,
            ticket,
        ):
            raise IdempotencyConflict
        if previous.requester_appointment != proof.appointment_id:
            raise StaffConflict
        return previous
    _candidate(users.get(subject_id), factor_id)
    if role == StaffRole.RESPONDER and StaffAppointment.objects.filter(user_id=subject_id).exists():
        raise StaffConflict
    change = StaffAccessRequest.objects.create(
        requester_id=proof.user_id,
        requester_appointment=proof.appointment_id,
        idempotency_key=key,
        subject_id=subject_id,
        subject_revision=_subject_revision(subject_id),
        role=role,
        factor_id=factor_id,
        proof_id=proof.proof_id,
        ticket=ticket,
        expires_at=min(proof.expires_at, proof.proved_at + MFA_MAX_AGE),
    )
    _audit("proposed", proof.user_id, subject_id, ticket, role=role, request_id=change.pk)
    return change


@transaction.atomic
def approve(
    proof: StaffProof, change_id: UUID, load_live_proof: Callable[[int], StaffProof | None]
) -> None:
    change = StaffAccessRequest.objects.select_for_update().filter(pk=change_id).first()
    if (
        not change
        or proof.user_id in (change.requester_id, change.subject_id)
        or proof.proof_id is None
    ):
        raise PermissionDenied
    users = _accounts(proof.user_id, change.requester_id, change.subject_id)
    role = StaffRole(change.role)
    capability = Capability.EMERGENCY if role == StaffRole.RESPONDER else Capability.GRANT
    _write_authority(proof, capability, load_live_proof)
    if change.approved_at and change.approver_id == proof.user_id:
        return
    if change.approved_at or change.expires_at <= timezone.now():
        raise StaffConflict
    proposer = load_live_proof(change.proof_id)
    if not proposer or (proposer.user_id, proposer.appointment_id) != (
        change.requester_id,
        change.requester_appointment,
    ):
        raise PermissionDenied
    require_capability(proposer, capability)
    if _subject_revision(change.subject_id) != change.subject_revision:
        raise StaffConflict
    _candidate(users.get(change.subject_id), change.factor_id)
    _appoint(users[change.subject_id], role, change.factor_id, change.ticket)
    change.approved_at = timezone.now()
    change.approver_id = proof.user_id
    change.save(update_fields=["approved_at", "approver_id"])
    _audit(
        "emergency_activated" if role == StaffRole.RESPONDER else "appointed",
        proof.user_id,
        change.subject_id,
        change.ticket,
        role=role,
        request_id=change.pk,
    )


@transaction.atomic
def deprovision(
    proof: StaffProof,
    subject_id: UUID,
    ticket: UUID,
    key: UUID,
    load_live_proof: Callable[[int], StaffProof | None],
) -> None:
    users = _accounts(proof.user_id, subject_id)
    _write_authority(proof, Capability.REVOKE, load_live_proof)
    if subject_id == proof.user_id or proof.proof_id is None:
        raise PermissionDenied
    previous = StaffAudit.objects.filter(
        actor_id=proof.user_id, action="deprovisioned", idempotency_key=key
    ).first()
    if previous:
        if (previous.subject_id, previous.ticket) != (subject_id, ticket):
            raise IdempotencyConflict
        return
    if not StaffAppointment.objects.filter(user_id=subject_id).exists():
        raise StaffConflict
    _retire(users[subject_id])
    _audit("deprovisioned", proof.user_id, subject_id, ticket, idempotency_key=key)


def expire_incidents() -> int:
    """Requests already enforce the deadline. Retire the expired group and flag under lock."""
    expired = StaffAppointment.objects.filter(ends_at__lte=timezone.now()).values_list(
        "user_id", flat=True
    )
    count = 0
    for uid in list(expired):
        with transaction.atomic():
            owners = _accounts(uid)
            old = StaffAppointment.objects.filter(user_id=uid, ends_at__lte=timezone.now()).first()
            if old:
                _retire(owners[uid])
                _audit("emergency_expired", None, uid, old.ticket, role=StaffRole.RESPONDER)
                count += 1
    return count


def retire_for_lifecycle(owner: User, ticket: UUID) -> None:
    """Caller holds the user lock. Revive access only through a new reviewed appointment."""
    current = StaffAppointment.objects.filter(user=owner).first()
    if current:
        _retire(owner)
        _audit("deprovisioned", None, owner.pk, ticket, role=current.role)
