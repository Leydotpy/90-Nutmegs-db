"""Bind catalogue commands to the approved platform identity and permission owners."""

from collections.abc import Callable
from functools import partial
from uuid import UUID

from django.core.exceptions import PermissionDenied

from domains.content.commands import Editor, Mandate
from domains.identity.account_state import verified_owner
from domains.identity.models import StaffAppointment, StaffRole, User
from domains.identity.staff import (
    PREFIX,
    Capability,
    StaffProof,
    appointment,
    require_capability,
    reviewed_factor,
)


def _current(user_id: UUID, appointment_id: UUID) -> Mandate:
    # Called inside the command transaction after locking the show. Lock the individual
    # grant too, so removing and re-adding a permission cannot revive a queued revision.
    owner = User.objects.select_for_update().filter(pk=user_id, is_active=True).first()
    if not owner or verified_owner(owner.email) != owner:
        raise PermissionDenied
    current = (
        StaffAppointment.objects.select_for_update()
        .filter(pk=appointment_id, user_id=owner.pk)
        .first()
    )
    if (
        not current
        or current != appointment(owner.pk)
        or current.role in {StaffRole.RECOVERY, StaffRole.RESPONDER}
        or not reviewed_factor(owner.pk, current.factor_id)
        or not owner.groups.filter(
            name=PREFIX + current.role,
            permissions__content_type__app_label="identity",
            permissions__content_type__model="staffappointment",
            permissions__codename=Capability.ENTER,
        ).exists()
    ):
        raise PermissionDenied
    grant = (
        User.user_permissions.through.objects.select_for_update(of=("self",))
        .filter(
            user_id=owner.pk,
            permission__content_type__app_label="content",
            permission__content_type__model="show",
            permission__codename="publish_catalogue",
        )
        .first()
    )
    if grant is None:
        raise PermissionDenied
    return Mandate(owner.pk, current.pk, grant.pk)


def recheck_publication(original: Mandate) -> None:
    """Execute only the previously approved revision under the same live tenure."""
    if _current(original.actor_id, original.appointment_id) != original:
        raise PermissionDenied


def _confirm(proof: StaffProof, reload_proof: Callable[[int], StaffProof | None]) -> Mandate:
    current = _current(proof.user_id, proof.appointment_id)
    if proof.proof_id is None or reload_proof(proof.proof_id) != proof:
        raise PermissionDenied
    require_capability(proof, Capability.ENTER)
    return current


def platform_editor(proof: StaffProof, reload_proof: Callable[[int], StaffProof | None]) -> Editor:
    """Bind the server-side provider lookup before entering a content service."""
    return partial(_confirm, proof, reload_proof)
