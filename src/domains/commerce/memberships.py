"""Only a verified source snapshot may advance a subscription. No checkout or payment I/O."""

from dataclasses import asdict, dataclass
from datetime import datetime
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.models import Episode
from domains.creators.authority import account, organization
from domains.identity.models import User

from .authority import Operator, Platform, lock_scope
from .models import Action, EntitlementGrant, Plan, Price, Source, Status, Subscription
from .records import Receipt, code, identifier, mutation, window


@dataclass(frozen=True)
class VerifiedPeriod:
    """DJ-13 internal handoff. Source and evidence are stable, locally assigned UUIDs."""

    source: UUID
    evidence: UUID
    sequence: int
    user: UUID
    price: UUID
    status: Status
    start: datetime
    end: datetime
    grace_until: datetime | None = None
    cancel_at_end: bool = False


END = {Status.CANCELED, Status.EXPIRED}
TRANSITIONS = {
    Status.PENDING: END | {Status.ACTIVE, Status.TRIALING},
    Status.TRIALING: END | {Status.ACTIVE, Status.TRIALING, Status.PAST_DUE, Status.PAUSED},
    Status.ACTIVE: END | {Status.ACTIVE, Status.PAST_DUE, Status.PAUSED},
    Status.PAST_DUE: END | {Status.ACTIVE, Status.PAUSED, Status.PAST_DUE},
    Status.PAUSED: END | {Status.ACTIVE},
}


def _validate(period: VerifiedPeriod) -> None:
    identifier(period.source)
    window(period.start, period.end)
    if (
        period.status not in Status.values
        or type(period.sequence) is not int
        or period.sequence < 1
        or type(period.cancel_at_end) is not bool
        or (period.cancel_at_end and period.status not in (Status.TRIALING, Status.ACTIVE))
    ):
        raise ValidationError("Invalid subscription period.")
    if period.grace_until is not None:
        window(period.end, period.grace_until)
        if period.status != Status.PAST_DUE:
            raise ValidationError("Grace requires a past-due period.")


@mutation()
def apply_period(period: VerifiedPeriod) -> Subscription:
    _validate(period)
    # Serialize the first delivery too. A suspension must never prevent a cancellation.
    if not User.objects.select_for_update().filter(pk=period.user).exists():
        raise PermissionDenied
    item = Price.objects.filter(pk=period.price).first()
    if not item:
        raise Conflict("unknown_price")
    plan = Plan.objects.select_for_update().get(pk=item.plan_id)
    item = Price.objects.select_for_update().get(pk=period.price)
    receipt = Receipt(period.source, plan.organization_id, period.evidence, "subscription.period")
    previous, digest = receipt.find(asdict(period))
    if previous:
        return Subscription.objects.get(pk=previous, user_id=period.user, source_id=period.source)
    row = Subscription.objects.select_for_update().filter(source_id=period.source).first()
    if not row:
        if period.sequence != 1 or period.status not in (
            Status.PENDING,
            Status.TRIALING,
            Status.ACTIVE,
        ):
            raise Conflict("reconcile_subscription")
        if plan.retired_at or item.retired_at:
            raise Conflict("product_retired")
        row = Subscription(user_id=period.user, source_id=period.source, price=item)
    else:
        if row.user_id != period.user or row.price_id != period.price:
            raise Conflict("subscription_scope")
        if row.version + 1 != period.sequence:
            raise Conflict("reconcile_subscription")
        if period.status not in TRANSITIONS.get(Status(row.status), set()):
            raise Conflict("invalid_transition")
        if period.status not in END and (
            period.start < row.start
            or period.end < row.end
            or (period.start > timezone.now() and period.start != row.start)
            or (period.status == Status.PAST_DUE and period.end != row.end)
        ):
            raise Conflict("reconcile_period")
    row.status = period.status
    row.start, row.end = period.start, period.end
    row.grace_until, row.cancel_at_end = period.grace_until, period.cancel_at_end
    row.version = period.sequence
    row.save()
    receipt.save(row.id, digest, version=row.version, reason=row.status, period=row)
    return row


@dataclass(frozen=True)
class Award:
    user: UUID
    show: UUID
    episode: UUID
    action: Action
    source: Source
    source_id: UUID
    start: datetime
    end: datetime


@mutation()
def grant(operator: Operator, award: Award, *, key: UUID) -> EntitlementGrant:
    identifier(award.source_id)
    window(award.start, award.end)
    if award.action not in Action.values or award.source not in Source.values:
        raise ValidationError("Invalid grant.")
    generation = lock_scope(operator.tenant, award.show)
    if operator.tenant:
        organization(operator.tenant)
    principal = operator.principal
    actor = principal.proof.user_id if isinstance(principal, Platform) else principal.subject
    # A manual action cannot certify a settled purchase or an imported right.
    if actor == award.user or award.source in (Source.PURCHASE, Source.MIGRATION):
        raise PermissionDenied
    for user in sorted({actor, award.user}):
        account(user)
    receipt = Receipt(operator.check(), operator.tenant, key, "grant.issue")
    previous, digest = receipt.find(asdict(award), generation)
    if previous:
        return EntitlementGrant.objects.get(pk=previous)
    if not Episode.objects.filter(pk=award.episode, show_id=award.show).exists():
        raise PermissionDenied
    row = EntitlementGrant.objects.create(
        user_id=award.user,
        episode_id=award.episode,
        stewardship_version=generation,
        action=award.action,
        source=award.source,
        source_id=award.source_id,
        valid_from=award.start,
        valid_until=award.end,
    )
    receipt.save(row.id, digest, reason=award.source)
    return row


@mutation()
def revoke(operator: Operator, show: UUID, grant_id: UUID, reason: str, *, key: UUID) -> None:
    generation = lock_scope(operator.tenant, show)
    receipt = Receipt(operator.check(), operator.tenant, key, "grant.revoke")
    previous, digest = receipt.find(show, grant_id, reason, generation)
    if previous:
        return
    row = (
        EntitlementGrant.objects.select_for_update(of=("self",))
        .filter(pk=grant_id, episode__show_id=show, stewardship_version=generation)
        .first()
    )
    if not row:
        raise PermissionDenied
    if row.revoked_at:
        raise Conflict("already_revoked")
    row.revoked_at, row.revoked_reason = timezone.now(), code(reason)
    row.save(update_fields=["revoked_at", "revoked_reason"])
    receipt.save(row.id, digest, version=2, reason=reason)
