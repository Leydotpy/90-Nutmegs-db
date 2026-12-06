"""Bridge the qualified provider's grant, originating device and reviewed staff factor."""

from collections.abc import Callable
from uuid import UUID

from allauth.account.authentication import get_authentication_records
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from oauth2_provider.models import get_refresh_token_model
from oauthlib.oauth2 import AccessDeniedError

from domains.identity.staff import (
    MFA_MAX_AGE,
    Capability,
    StaffProof,
    appointment,
    require_capability,
)
from tests.bff import issuer as bff
from tests.bff.models import AdminProof
from tests.mfa_sessions.grants import live_device


class Authorization(bff.Authorization):
    def staff_eligible(self, request):
        return appointment(request.user.pk) is not None

    def staff_proof(self, request):
        records = get_authentication_records(request, request.user)
        if any(r.get("method") == "mfa" and r.get("type") == "recovery_codes" for r in records):
            return None
        evidence = super().staff_proof(request)
        current = appointment(request.user.pk)
        if not evidence or not current:
            return None
        factor, stamp = evidence
        try:
            require_capability(
                StaffProof(current.user_id, current.pk, factor, stamp, stamp + MFA_MAX_AGE),
                Capability.ENTER,
            )
        except PermissionDenied:
            return None
        return evidence


class Validator(bff.Validator):
    def authorization_deadline(self, request, stamp, policy):
        deadline = super().authorization_deadline(request, stamp, policy)
        if request.client.client_id == bff.ADMIN:
            current = appointment(request.user.pk)
            if not current:
                raise AccessDeniedError(request=request)
            if current.ends_at:
                deadline = min(deadline, current.ends_at)
        return deadline

    def bind_staff_proof(self, window, factor, stamp):
        current = appointment(window.user_id)
        if not current:
            raise AccessDeniedError()
        try:
            require_capability(
                StaffProof(current.user_id, current.pk, factor.pk, stamp, window.expires_at),
                Capability.ENTER,
            )
        except PermissionDenied as exc:
            raise AccessDeniedError() from exc
        AdminProof.objects.create(
            window=window, factor=factor, appointment=current, proved_at=stamp
        )

    @staticmethod
    def staff_window(request, **lookup):
        binding = (
            AdminProof.objects.select_related("window")
            .filter(window__user=request.user, window__client=request.client, **lookup)
            .first()
        )
        return binding is not None and checked_proof(binding, Capability.ENTER) is not None


def checked_proof(binding, capability):
    if not binding.appointment_id or not binding.proved_at:
        return None
    proof = StaffProof(
        binding.window.user_id,
        binding.appointment_id,
        binding.factor_id,
        binding.proved_at,
        binding.window.expires_at,
        binding.pk,
    )
    try:
        require_capability(proof, capability)
    except PermissionDenied:
        return None
    return proof


def active_bindings():
    return AdminProof.objects.select_related("window").filter(
        appointment__isnull=False,
        window__client__client_id=bff.ADMIN,
        window__issuer=settings.AUTH_ISSUER,
        window__expires_at__gt=timezone.now(),
    )


def live_proof(proof_id, scope="staff.manage", capability=Capability.ENTER):
    binding = active_bindings().filter(pk=proof_id).first()
    if not binding or not live_device(window=binding.window):
        return None
    access = (
        get_refresh_token_model()
        .objects.select_related("access_token")
        .filter(
            token_family=binding.window.family,
            application_id=binding.window.client_id,
            user_id=binding.window.user_id,
            revoked__isnull=True,
            access_token__expires__gt=timezone.now(),
        )
        .first()
    )
    if not access or not access.access_token.allow_scopes([scope]):
        return None
    return checked_proof(binding, capability)


def bearer_proof(token, scope):
    if (
        token.application.client_id != bff.ADMIN
        or not token.allow_scopes([scope])
        or token.resource != [settings.ISSUER_CLIENTS[bff.ADMIN]["resource"]]
    ):
        raise PermissionDenied
    family = (
        get_refresh_token_model()
        .objects.filter(access_token=token, revoked__isnull=True)
        .values("token_family")
    )
    binding = (
        active_bindings().filter(window__family__in=family, window__user_id=token.user_id).first()
    )
    proof = live_proof(binding.pk, scope) if binding else None
    if not proof:
        raise PermissionDenied
    return proof


def console_access(request):
    if (
        not request.user.is_authenticated
        or request.build_absolute_uri("/") != settings.AUTH_ISSUER + "/"
    ):
        return False
    bindings = active_bindings().filter(
        window__user=request.user,
        window__devicegrant__device__session_key=request.session.session_key,
    )
    for binding in bindings:
        if live_proof(binding.pk, "staff.read", Capability.AUDIT):
            return True
    return False


def platform_actor(
    verified_token, capability: Capability, *, authorize_target: Callable[[UUID], bool]
) -> UUID:
    """Entry check for a later domain command; the domain must authorize its object and approvals."""
    if capability not in {
        Capability.BILLING,
        Capability.EXPORT,
        Capability.MODERATE,
        Capability.DESTRUCTIVE,
    }:
        raise PermissionDenied
    proof = bearer_proof(verified_token, "staff.action")
    require_capability(proof, capability)
    if not authorize_target(proof.user_id):
        raise PermissionDenied
    return proof.user_id
