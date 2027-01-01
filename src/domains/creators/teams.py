"""In-app invitations bind a verified subject. No bearer links or address matching."""

from datetime import timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from domains.content.commands import Conflict

from .authority import (
    Capability,
    Studio,
    account,
    authorize,
    expect,
    label,
    log,
    operation,
    organization,
    permission,
    retry,
)
from .models import CreatorProfile, Invitation, Membership, Organization, Role


@operation()
def profile(studio: Studio, name: str, *, bio: str = "", version: int = 0) -> CreatorProfile:
    studio.check(Capability.EDIT)
    if not isinstance(bio, str) or len(bio) > 1000:
        raise ValidationError("Invalid biography.")
    row = CreatorProfile.objects.select_for_update().filter(pk=studio.subject).first()
    expect(row.version if row else 0, version)
    if row is None:
        row = CreatorProfile(user_id=studio.subject, version=0)
    row.name, row.bio = label(name, 100), bio.strip()
    row.version += 1
    row.save()
    log(studio.subject, None, "profile.save", row.pk, row.version)
    return row


@operation()
def create_organization(studio: Studio, name: str, *, key: UUID) -> Organization:
    studio.check(Capability.TEAM)
    if not CreatorProfile.objects.filter(pk=studio.subject).exists():
        raise PermissionDenied
    previous, digest = retry(studio, None, "organization.create", key, name)
    if previous:
        return Organization.objects.get(pk=previous, owner_id=studio.subject)
    org = Organization.objects.create(owner_id=studio.subject, name=label(name))
    log(studio.subject, org.pk, "organization.create", org.pk, key=key, fingerprint=digest)
    return org


def _delegable(org: Organization, actor: UUID, role: str) -> None:
    if role not in Role.values or (org.owner_id != actor and role in (Role.ADMIN, Role.PUBLISHER)):
        raise PermissionDenied


@operation()
def invite(studio: Studio, tenant: UUID, recipient: UUID, role: Role, *, key: UUID) -> Invitation:
    org = organization(tenant)
    if recipient in (studio.subject, org.owner_id):
        raise PermissionDenied
    for subject in sorted((studio.subject, recipient)):
        account(subject)
    grant = authorize(studio, org, Capability.TEAM)
    _delegable(org, studio.subject, role)
    previous, digest = retry(studio, tenant, "team.invite", key, recipient, role)
    if previous:
        return Invitation.objects.get(pk=previous, organization=org)
    if Membership.objects.filter(organization=org, profile_id=recipient, active=True).exists():
        raise Conflict("already_member")
    now = timezone.now()
    pending = Invitation.objects.filter(
        organization=org, recipient_id=recipient, accepted_at=None, revoked_at=None
    )
    pending.filter(expires_at__lte=now).update(revoked_at=now)
    if pending.exists():
        raise Conflict("invitation_pending")
    invitation = Invitation.objects.create(
        organization=org,
        invited_by_id=studio.subject,
        inviter_version=grant.grant_id,
        recipient_id=recipient,
        role=role,
        expires_at=now + timedelta(hours=48),
    )
    log(studio.subject, tenant, "team.invite", invitation.id, key=key, fingerprint=digest)
    return invitation


def _pending(org: Organization, invite_id: UUID) -> Invitation:
    row = Invitation.objects.select_for_update().filter(pk=invite_id, organization=org).first()
    if not row:
        raise PermissionDenied
    if row.accepted_at or row.revoked_at or row.expires_at <= timezone.now():
        raise Conflict("invitation_unavailable")
    return row


@operation()
def revoke_invite(studio: Studio, tenant: UUID, invite_id: UUID) -> None:
    org = organization(tenant)
    authorize(studio, org, Capability.TEAM)
    row = _pending(org, invite_id)
    _delegable(org, studio.subject, row.role)
    row.revoked_at = timezone.now()
    row.save(update_fields=["revoked_at"])
    log(studio.subject, tenant, "team.revoke_invite", row.id)


@operation()
def accept(studio: Studio, tenant: UUID, invite_id: UUID) -> Membership:
    org = organization(tenant)
    invitation = _pending(org, invite_id)
    if invitation.recipient_id != studio.subject:
        raise PermissionDenied
    for subject in sorted((studio.subject, invitation.invited_by_id)):
        account(subject)
    studio.check(Capability.TEAM)
    if not CreatorProfile.objects.filter(pk=studio.subject).exists():
        raise PermissionDenied
    inviter = permission(org, invitation.invited_by_id, Capability.TEAM)
    if inviter.grant_id != invitation.inviter_version:
        raise PermissionDenied
    _delegable(org, inviter.actor_id, invitation.role)
    row, created = Membership.objects.get_or_create(
        organization=org, profile_id=studio.subject, defaults={"role": invitation.role}
    )
    if not created:
        if row.active:
            raise Conflict("already_member")
        row.active = True
        row.version += 1
        row.role = invitation.role
        row.save()
    invitation.accepted_at = timezone.now()
    if invitation.accepted_at >= invitation.expires_at:
        raise Conflict("invitation_unavailable")
    invitation.save(update_fields=["accepted_at"])
    log(studio.subject, tenant, "team.accept", invitation.id, row.version)
    log(studio.subject, tenant, "team.join", row.id, row.version)
    return row


@operation()
def change_member(
    studio: Studio, tenant: UUID, membership_id: UUID, version: int, *, role: Role | None
) -> Membership:
    org = organization(tenant)
    authorize(studio, org, Capability.TEAM)
    row = (
        Membership.objects.select_for_update()
        .filter(pk=membership_id, organization=org, active=True)
        .first()
    )
    if not row or row.profile_id in (studio.subject, org.owner_id):
        raise PermissionDenied
    _delegable(org, studio.subject, row.role)
    expect(row.version, version)
    if role is None:
        row.active = False
    else:
        _delegable(org, studio.subject, role)
        row.role = role
    row.version += 1
    row.save()
    log(studio.subject, tenant, "team.change" if role else "team.remove", row.id, row.version)
    return row
