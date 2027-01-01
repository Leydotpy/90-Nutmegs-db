"""Only a live, stepped-up tenant owner or platform commercial operator may write."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied

from domains.content.models import Ownership, Show
from domains.creators import authority
from domains.creators.models import Stewardship
from domains.identity.models import StaffAppointment, StaffRole, User
from domains.identity.staff import Capability, StaffProof, require_capability


@dataclass(frozen=True)
class Platform:
    proof: StaffProof
    reload: Callable[[int], StaffProof | None]

    def check(self) -> UUID:
        proof = self.proof
        authority.account(proof.user_id)
        if (
            proof.proof_id is None
            or self.reload(proof.proof_id) != proof
            or not StaffAppointment.objects.select_for_update()
            .filter(pk=proof.appointment_id, user_id=proof.user_id, role=StaffRole.BILLING)
            .exists()
        ):
            raise PermissionDenied
        require_capability(proof, Capability.BILLING)
        if (
            not User.user_permissions.through.objects.select_for_update(of=("self",))
            .filter(
                user_id=proof.user_id,
                permission__content_type__app_label="commerce",
                permission__content_type__model="plan",
                permission__codename="manage_commerce",
            )
            .exists()
        ):
            raise PermissionDenied
        return proof.user_id


@dataclass(frozen=True)
class Operator:
    tenant: UUID | None
    principal: authority.Studio | Platform

    def check(self) -> UUID:
        if self.tenant is None and isinstance(self.principal, Platform):
            return self.principal.check()
        if self.tenant and isinstance(self.principal, authority.Studio):
            org = authority.organization(self.tenant)
            return authority.authorize(self.principal, org, authority.Capability.COMMERCE).actor_id
        raise PermissionDenied


def lock_scope(tenant: UUID | None, show: UUID) -> int | None:
    if tenant:
        return authority.steward(tenant, show).version
    if not Show.objects.select_for_update().filter(pk=show, ownership=Ownership.PLATFORM).exists():
        raise PermissionDenied
    return None


def current_scope(show: Show) -> tuple[UUID | None, int | None]:
    if show.ownership == Ownership.PLATFORM:
        return None, None
    row = Stewardship.objects.filter(show=show).first()
    if not row or show.ownership != Ownership.ORGANIZATION:
        raise PermissionDenied
    return row.organization_id, row.version
