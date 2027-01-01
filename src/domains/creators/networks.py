"""A network groups shows. Only an accepted, current transfer can change stewardship."""

from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.models import Episode, Season, State
from domains.media.intents import ACTIVE
from domains.media.models import AssetVersion

from .authority import (
    FRESH,
    Capability,
    Studio,
    account,
    authorize,
    expect,
    label,
    log,
    operation,
    organization,
    retry,
    steward,
)
from .models import Network, NetworkShow, Organization, Stewardship, Transfer


@operation()
def create_network(
    studio: Studio, tenant: UUID, name: str, *, description: str = "", key: UUID
) -> Network:
    org = organization(tenant)
    authorize(studio, org, Capability.NETWORK)
    previous, digest = retry(studio, tenant, "network.create", key, name, description)
    if previous:
        return Network.objects.get(pk=previous, organization=org)
    if len(description) > 1000:
        raise ValidationError("Invalid description.")
    if Network.objects.filter(organization=org, name=label(name)).exists():
        raise Conflict("network_conflict")
    row = Network.objects.create(organization=org, name=label(name), description=description)
    log(studio.subject, tenant, "network.create", row.pk, key=key, fingerprint=digest)
    return row


@operation()
def associate(
    studio: Studio, tenant: UUID, network_id: UUID, show_id: UUID, version: int, *, include: bool
) -> None:
    assignment = steward(tenant, show_id)
    authorize(studio, organization(tenant), Capability.NETWORK)
    expect(assignment.version, version)
    if not Network.objects.filter(pk=network_id, organization_id=tenant).exists():
        raise PermissionDenied
    if type(include) is not bool:
        raise ValidationError("Expected membership state.")
    links = NetworkShow.objects.filter(network_id=network_id, stewardship=assignment)
    if include == links.exists():
        return
    if include:
        NetworkShow.objects.create(network_id=network_id, stewardship=assignment)
    else:
        links.delete()
    log(
        studio.subject, tenant, "network.include" if include else "network.remove", show_id, version
    )


def _parties(source: UUID, destination: UUID) -> tuple[Organization, Organization]:
    if source == destination:
        raise Conflict("same_organization")
    parties = {pk: organization(pk) for pk in sorted([source, destination])}
    if parties[source].owner_id == parties[destination].owner_id:
        raise Conflict("independent_owner_required")
    return parties[source], parties[destination]


def _clear(assignment: Stewardship) -> None:
    show = assignment.show
    if (
        show.status == State.SCHEDULED
        or Episode.objects.filter(show=show, status=State.SCHEDULED).exists()
        or Season.objects.filter(show=show, status=State.SCHEDULED).exists()
        or AssetVersion.objects.filter(asset__show=show, state__in=ACTIVE).exists()
    ):
        raise Conflict("resolve_pending_work")


@operation()
def propose(
    studio: Studio, tenant: UUID, show_id: UUID, version: int, destination: UUID, *, key: UUID
) -> Transfer:
    assignment = steward(tenant, show_id)
    origin, target = _parties(tenant, destination)
    grant = studio.check(Capability.TRANSFER)
    if origin.owner_id != studio.subject or not grant.proved_at:
        raise PermissionDenied
    expect(assignment.version, version)
    previous, digest = retry(studio, tenant, "transfer.propose", key, show_id, version, destination)
    if previous:
        return Transfer.objects.get(pk=previous, origin=origin)
    _clear(assignment)
    now = timezone.now()
    pending = Transfer.objects.filter(show=assignment, accepted_at=None, revoked_at=None)
    pending.filter(expires_at__lte=now).update(revoked_at=now)
    if pending.exists():
        raise Conflict("transfer_pending")
    row = Transfer.objects.create(
        show=assignment,
        version=version,
        origin=origin,
        destination=target,
        proposed_by_id=studio.subject,
        expires_at=min(grant.expires_at, grant.proved_at + FRESH),
    )
    log(studio.subject, tenant, "transfer.propose", row.id, version, key=key, fingerprint=digest)
    return row


@operation()
def rescind(studio: Studio, tenant: UUID, show_id: UUID, transfer_id: UUID) -> None:
    assignment = steward(tenant, show_id)
    authorize(studio, organization(tenant), Capability.TRANSFER)
    changed = Transfer.objects.filter(
        pk=transfer_id, origin_id=tenant, show=assignment, accepted_at=None, revoked_at=None
    ).update(revoked_at=timezone.now())
    if not changed:
        raise Conflict("transfer_unavailable")
    log(studio.subject, tenant, "transfer.rescind", transfer_id, assignment.version)


@operation()
def accept_transfer(
    studio: Studio, tenant: UUID, transfer_id: UUID, show_id: UUID, version: int
) -> Stewardship:
    origin_id = (
        Transfer.objects.filter(pk=transfer_id, destination_id=tenant, show_id=show_id)
        .values_list("origin_id", flat=True)
        .first()
    )
    if not origin_id:
        raise PermissionDenied
    assignment = steward(origin_id, show_id)
    source, destination = _parties(origin_id, tenant)
    if studio.subject != destination.owner_id:
        raise PermissionDenied
    for owner in sorted((source.owner_id, destination.owner_id)):
        account(owner)
    authorize(studio, destination, Capability.TRANSFER)
    expect(assignment.version, version)
    _clear(assignment)
    proposal = Transfer.objects.select_for_update().get(pk=transfer_id)
    now = timezone.now()
    if (
        proposal.accepted_at
        or proposal.revoked_at
        or now >= proposal.expires_at
        or proposal.version != version
        or source.owner_id != proposal.proposed_by_id
    ):
        raise Conflict("transfer_unavailable")
    proposal.accepted_at = now
    proposal.save(update_fields=["accepted_at"])
    NetworkShow.objects.filter(stewardship=assignment).delete()
    assignment.organization = destination
    assignment.version += 1
    assignment.save()
    log(
        studio.subject,
        tenant,
        "transfer.accept",
        transfer_id,
        assignment.version,
        previous=origin_id,
    )
    log(studio.subject, tenant, "show.transfer", show_id, assignment.version, previous=origin_id)
    return assignment
