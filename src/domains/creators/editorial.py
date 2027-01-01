"""Creators authorizes changes. Content owns the draft, revision history and release state."""

from dataclasses import asdict
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.utils import timezone

from domains.content import services as catalogue
from domains.content.commands import (
    Conflict,
    Draft,
    Mandate,
    OrganizationEditor,
    Schedule,
    ShowDraft,
)
from domains.content.models import Episode, PublicationRevision, Season, Show, Visibility
from domains.content.services import Item, Target
from domains.media.models import AssetVersion, Kind, Registration, Role, State

from .authority import (
    Capability,
    Studio,
    account,
    authorize,
    expect,
    log,
    operation,
    organization,
    permission,
    retry,
    steward,
)
from .models import Decision, Review, Stewardship


def _grant(studio: Studio, tenant: UUID, show_id: UUID, capability: Capability) -> Mandate:
    steward(tenant, show_id)
    return authorize(studio, organization(tenant), capability)


def media_editor(studio: Studio, tenant: UUID, show_id: UUID) -> OrganizationEditor:
    """Reuse DJ-09. The callback reloads permissions on both sides of provider I/O."""
    return OrganizationEditor(
        tenant, show_id, "media", lambda: _grant(studio, tenant, show_id, Capability.MEDIA)
    )


@operation()
def create(studio: Studio, tenant: UUID, draft: Draft, *, key: UUID) -> Item:
    show_id = None if isinstance(draft, ShowDraft) else draft.show_id
    generation = steward(tenant, show_id).version if show_id else None
    org = organization(tenant)
    grant = authorize(studio, org, Capability.EDIT)
    previous, digest = retry(
        studio, tenant, "draft.create", key, type(draft).__name__, asdict(draft), generation
    )
    if previous and not show_id:
        if not Stewardship.objects.filter(pk=previous, organization=org).exists():
            raise PermissionDenied
    editor = OrganizationEditor(tenant, show_id, "create", lambda: grant)
    item = catalogue.create_organization(editor, draft, key=key)
    if previous is None:
        if isinstance(item, Show):
            Stewardship.objects.create(show=item, organization=org)
        log(studio.subject, tenant, "draft.create", item.pk, key=key, fingerprint=digest)
    return item


@operation()
def edit(studio: Studio, tenant: UUID, target: Target, draft: Draft) -> Item:
    grant = _grant(studio, tenant, target.show_id, Capability.EDIT)
    editor = OrganizationEditor(tenant, target.show_id, "edit", lambda: grant)
    item = catalogue.replace_draft(editor, target, draft)
    log(studio.subject, tenant, "draft.edit", item.pk, item.version)
    return item


def _ready(item: Item, version_id: UUID | None) -> Registration | None:
    if not item.title.strip() or not item.description.strip():
        raise Conflict("incomplete_metadata")
    if isinstance(item, Season):
        if version_id is not None:
            raise Conflict("unexpected_asset")
        return None
    if isinstance(item, Episode):
        if item.visibility != Visibility.PUBLIC and not item.premium_available_at:
            raise Conflict("commercial_policy_unavailable")
        if (
            item.visibility == Visibility.PUBLIC and not item.public_available_at
        ) or not item.duration_ms:
            raise Conflict("incomplete_metadata")
    if not version_id:
        raise Conflict("asset_not_ready")
    show_id = item.show_id if isinstance(item, Episode) else item.pk
    version = (
        AssetVersion.objects.select_for_update(of=("self",))
        .select_related("asset", "registration__variant")
        .filter(
            Q(asset__episode_id=item.pk)
            if isinstance(item, Episode)
            else Q(asset__episode__isnull=True),
            pk=version_id,
            state=State.READY,
            asset__source=None,
            asset__tenant_id=show_id,
            asset__show_id=show_id,
            registration__variant__isnull=False,
        )
        .first()
    )
    if not version:
        raise Conflict("asset_not_ready")
    variant = version.registration.variant
    if isinstance(item, Show):
        if (
            not item.language.strip()
            or version.asset.kind != Kind.IMAGE
            or variant.role != Role.ARTWORK
        ):
            raise Conflict("artwork_required")
    elif (
        version.asset.kind not in (Kind.AUDIO, Kind.VIDEO)
        or variant.role != Role.MASTER
        or variant.duration_ms != item.duration_ms
    ):
        raise Conflict("master_mismatch")
    if version.asset.versions.filter(
        revision__gt=version.revision, registration__isnull=False
    ).exists():
        raise Conflict("superseded_asset")
    return version.registration


def _draft(assignment: Stewardship, target: Target) -> tuple[Item, PublicationRevision]:
    return catalogue.review_draft(assignment.show, target)


@operation()
def submit(
    studio: Studio, tenant: UUID, target: Target, *, asset_version: UUID | None, key: UUID
) -> Review:
    assignment = steward(tenant, target.show_id)
    authorize(studio, organization(tenant), Capability.EDIT)
    previous, digest = retry(
        studio, tenant, "review.submit", key, asdict(target), asset_version, assignment.version
    )
    if previous:
        return Review.objects.get(pk=previous, organization_id=tenant)
    item, revision = _draft(assignment, target)
    registration = _ready(item, asset_version)
    if Review.objects.filter(
        draft=revision,
        stewardship_version=assignment.version,
        decision__in=(Decision.PENDING, Decision.APPROVED),
    ).exists():
        raise Conflict("open_review")
    row = Review.objects.create(
        draft=revision,
        registration=registration,
        organization_id=tenant,
        stewardship_version=assignment.version,
        submitted_by_id=studio.subject,
    )
    log(studio.subject, tenant, "review.submit", row.id, key=key, fingerprint=digest)
    return row


def _review(assignment: Stewardship, review_id: UUID, draft: PublicationRevision) -> Review:
    review = (
        Review.objects.select_for_update()
        .filter(
            pk=review_id,
            organization_id=assignment.organization_id,
            draft=draft,
            stewardship_version=assignment.version,
        )
        .first()
    )
    if not review:
        raise PermissionDenied
    return review


@operation()
def decide(
    studio: Studio,
    tenant: UUID,
    target: Target,
    review_id: UUID,
    version: int,
    decision: Decision,
    *,
    rights_ticket: UUID | None = None,
) -> Review:
    assignment = steward(tenant, target.show_id)
    grant = authorize(studio, organization(tenant), Capability.PUBLISH)
    item, revision = _draft(assignment, target)
    row = _review(assignment, review_id, revision)
    expect(row.version, version)
    if decision not in (Decision.APPROVED, Decision.REJECTED, Decision.REVOKED) or (
        row.decision != Decision.PENDING
        and not (row.decision == Decision.APPROVED and decision == Decision.REVOKED)
    ):
        raise Conflict("invalid_transition")
    if decision == Decision.APPROVED:
        if studio.subject in (row.submitted_by_id, revision.publicationaudit.actor_id):
            raise PermissionDenied
        if not isinstance(rights_ticket, UUID) or not rights_ticket.int:
            raise Conflict("rights_required")
        _ready(item, row.registration_id)
        row.rights_ticket = rights_ticket
    row.decision = decision
    row.decided_by_id = studio.subject
    row.decided_at = timezone.now()
    row.grant_version = grant.grant_id
    row.version += 1
    row.save()
    log(studio.subject, tenant, "review." + decision, row.id, row.version)
    return row


def _approval(row: Review, grant: Mandate) -> UUID:
    if (
        row.decision != Decision.APPROVED
        or not row.rights_ticket
        or row.decided_by_id != grant.actor_id
        or row.grant_version != grant.grant_id
    ):
        raise PermissionDenied
    return row.rights_ticket


@operation()
def publish(
    studio: Studio,
    tenant: UUID,
    target: Target,
    review_id: UUID,
    *,
    schedule: Schedule | None = None,
    check_plan: catalogue.PlanCheck | None = None,
) -> Item:
    assignment = steward(tenant, target.show_id)
    grant = authorize(studio, organization(tenant), Capability.PUBLISH)
    item, revision = _draft(assignment, target)
    row = _review(assignment, review_id, revision)
    ticket = _approval(row, grant)
    _ready(item, row.registration_id)
    editor = OrganizationEditor(tenant, target.show_id, "publish", lambda: grant)
    item = catalogue.release(
        editor, target, rights_ticket=ticket, schedule=schedule, check_plan=check_plan
    )
    log(
        studio.subject,
        tenant,
        "draft.schedule" if schedule else "draft.publish",
        item.pk,
        item.version,
    )
    return item


@operation()
def cancel(studio: Studio, tenant: UUID, target: Target) -> Item:
    grant = _grant(studio, tenant, target.show_id, Capability.PUBLISH)
    editor = OrganizationEditor(tenant, target.show_id, "publish", lambda: grant)
    item = catalogue.cancel(editor, target)
    log(studio.subject, tenant, "draft.cancel", item.pk, item.version)
    return item


@operation()
def release_due(target: Target, *, check_plan: catalogue.PlanCheck | None = None) -> bool:
    """Scheduler only. The approved mandate is a narrow delegation for this scheduled version."""
    assignment = Stewardship.objects.filter(pk=target.show_id).first()
    if not assignment:
        raise PermissionDenied
    tenant = assignment.organization_id

    def recheck(grant: Mandate) -> None:
        current = steward(tenant, target.show_id)
        org = organization(tenant)
        account(grant.actor_id)
        if permission(org, grant.actor_id, Capability.PUBLISH) != grant:
            raise PermissionDenied
        revision = PublicationRevision.objects.get(**asdict(target))
        review = Review.objects.filter(
            organization=org,
            stewardship_version=current.version,
            decision=Decision.APPROVED,
            draft__show_id=target.show_id,
            draft__kind=target.kind,
            draft__object_id=target.object_id,
            draft__version=target.version - 1,
        ).first()
        if not review or _approval(review, grant) != revision.publicationaudit.rights_ticket:
            raise PermissionDenied
        item = catalogue.lock_item(current.show, target)
        _ready(item, review.registration_id)

    published = catalogue.release_due(target, recheck, organization=True, check_plan=check_plan)
    if published:
        audit = PublicationRevision.objects.get(**asdict(target)).publicationaudit
        log(audit.actor_id, tenant, "draft.release_due", target.object_id, target.version + 1)
    return published
