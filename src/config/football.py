"""Bind global football curation to a live staff action and a distinct direct grant."""

from collections.abc import Callable
from functools import partial
from uuid import UUID

from django.core.exceptions import PermissionDenied

from domains.football.facts import Editor
from domains.identity.models import StaffAppointment, StaffRole, User
from domains.identity.staff import Capability, StaffProof, require_capability


def _confirm(proof: StaffProof, reload_proof: Callable[[int], StaffProof | None]) -> UUID:
    owner = User.objects.select_for_update().filter(pk=proof.user_id, is_active=True).first()
    if not owner:
        raise PermissionDenied
    current = (
        StaffAppointment.objects.select_for_update()
        .filter(pk=proof.appointment_id, user_id=owner.pk)
        .first()
    )
    if not current or current.role in {StaffRole.RECOVERY, StaffRole.RESPONDER}:
        raise PermissionDenied
    grant = (
        User.user_permissions.through.objects.select_for_update(of=("self",))
        .filter(
            user_id=owner.pk,
            permission__content_type__app_label="football",
            permission__content_type__model="entity",
            permission__codename="curate_football",
        )
        .first()
    )
    if grant is None or proof.proof_id is None or reload_proof(proof.proof_id) != proof:
        raise PermissionDenied
    require_capability(proof, Capability.ENTER)
    return owner.pk


def football_editor(proof: StaffProof, reload_proof: Callable[[int], StaffProof | None]) -> Editor:
    return partial(_confirm, proof, reload_proof)
