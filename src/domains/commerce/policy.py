"""The only evaluator of product access. Inputs are server bindings, never a client verdict."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from domains.content.models import Episode, Visibility
from domains.content.selectors import release_window, released_episode
from domains.creators.authority import account

from .authority import current_scope
from .models import Action, EntitlementGrant, EpisodePlanRule, PlanBenefit, Status, Subscription
from .products import scope


@dataclass(frozen=True)
class Resource:
    tenant: UUID | None
    show: UUID
    episode: UUID


@dataclass(frozen=True)
class Access:
    """The trusted local adapter verifies the access token and revocation before returning this."""

    subject: UUID
    grant: UUID
    issuer: str
    client: str
    audience: str
    scopes: frozenset[str]
    expires_at: datetime


@dataclass(frozen=True)
class Listener:
    subject: UUID
    grant: UUID
    audience: str
    reload: Callable[[UUID], Access | None]

    def current(self, permission: str) -> datetime:
        account(self.subject)
        proof = self.reload(self.grant)
        if (
            not isinstance(proof, Access)
            or not self.grant.int
            or not self.audience
            or proof.subject != self.subject
            or proof.grant != self.grant
            or proof.issuer != settings.AUTH_ISSUER
            or proof.client != "90nutmegs-web"
            or proof.audience != self.audience
            or permission not in proof.scopes
            or timezone.is_naive(proof.expires_at)
            or proof.expires_at <= timezone.now()
        ):
            raise PermissionDenied
        return proof.expires_at


@dataclass(frozen=True)
class Eligibility:
    subject: UUID
    resource: Resource
    action: Action
    target: UUID
    audience: str
    expires_at: datetime


@dataclass(frozen=True)
class Gate:
    """Authoritative device, programme, participation or sponsor eligibility lookup."""

    target: UUID
    reload: Callable[[UUID, UUID, Action], Eligibility | None]


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    reason: str
    action: Action
    required_plan: str | None = None
    preview_allowed: bool = False
    expires_at: datetime | None = None
    subscription: UUID | None = None
    entitlement: UUID | None = None
    generation: int | None = None
    revision: int = 0
    preview_ms: int = 0
    target: UUID | None = None


EXTRA_GATE = {Action.DOWNLOAD, Action.LIVE, Action.PARTICIPATE, Action.SPONSOR}
PUBLIC = {Action.METADATA, Action.STREAM}


def earliest(*values: datetime | None) -> datetime | None:
    return min((value for value in values if value is not None), default=None)


def _benefit(
    decision: AccessDecision, user: UUID, item: Episode, tenant: UUID | None, at: datetime
) -> AccessDecision:
    direct = EntitlementGrant.objects.filter(
        user_id=user, episode=item, action=decision.action, stewardship_version=decision.generation
    )
    grant = (
        direct.filter(revoked_at=None, valid_from__lte=at, valid_until__gt=at)
        .order_by("-valid_until", "pk")
        .first()
    )
    if grant:
        return replace(
            decision,
            allowed=True,
            reason="entitlement",
            entitlement=grant.pk,
            expires_at=earliest(decision.expires_at, grant.valid_until),
        )

    denial = "subscription_required"
    if item.visibility != Visibility.ENTITLEMENT:
        benefits = scope(item.show_id, decision.generation)
        plans = PlanBenefit.objects.filter(
            benefits, Q(plan__organization_id=tenant), action=decision.action
        ).values("plan_id")
        periods = Subscription.objects.filter(user_id=user, price__plan_id__in=plans)
        if decision.required_plan:
            periods = periods.filter(
                Q(price__plan__code=decision.required_plan)
                | Q(price__plan__includes__code=decision.required_plan)
            )
        active = (
            periods.filter(
                Q(status__in=[Status.TRIALING, Status.ACTIVE], end__gt=at)
                | Q(status=Status.PAST_DUE, end__lte=at, grace_until__gt=at),
                start__lte=at,
            )
            .order_by("-end", "pk")
            .first()
        )
        if active:
            grace = active.status == Status.PAST_DUE
            return replace(
                decision,
                allowed=True,
                reason="grace" if grace else active.status,
                subscription=active.pk,
                expires_at=earliest(
                    decision.expires_at, active.grace_until if grace else active.end
                ),
            )
        if periods.filter(
            Q(end__lte=at) | Q(status__in=[Status.CANCELED, Status.EXPIRED])
        ).exists():
            denial = "expired"
    else:
        denial = "entitlement_required"
    if direct.filter(revoked_at__isnull=False).exists():
        denial = "revoked"
    elif direct.filter(valid_until__lte=at).exists():
        denial = "expired"
    return replace(decision, reason=denial)


class AccessPolicy:
    @staticmethod
    @transaction.atomic
    def evaluate(
        viewer: Listener | None, resource: Resource, action: Action, *, gate: Gate | None = None
    ) -> AccessDecision:
        denied = AccessDecision(False, "unavailable", action)
        if not isinstance(action, Action) or (
            viewer is not None and not isinstance(viewer, Listener)
        ):
            return denied
        at = timezone.now()
        item = released_episode(resource.episode, at)
        if not item or item.show_id != resource.show:
            return denied
        try:
            tenant, generation = current_scope(item.show)
            if resource.tenant != tenant:
                return denied
            deadline = viewer.current("listener." + action.value) if viewer is not None else None
        except PermissionDenied:
            return denied
        at = timezone.now()
        phase = release_window(item, at)
        if phase == "closed":
            return replace(denied, reason="not_yet_released")
        preview = 0 < item.preview_ms < (item.duration_ms or 0)
        required = None
        if item.visibility == Visibility.PLAN:
            required = (
                EpisodePlanRule.objects.filter(
                    Q(plan__organization_id=tenant), episode=item, stewardship_version=generation
                )
                .values_list("plan__code", flat=True)
                .first()
            )
            if not required:
                return denied
        base = replace(
            denied,
            required_plan=required,
            preview_allowed=preview,
            generation=generation,
            revision=item.version,
            preview_ms=item.preview_ms,
            expires_at=deadline,
        )
        if action == Action.PREVIEW:
            return replace(base, allowed=preview, reason="preview" if preview else "no_preview")
        if phase == "public" and action in PUBLIC:
            return replace(base, allowed=True, reason="public")
        if viewer is None:
            return replace(base, reason="login_required")
        if action in EXTRA_GATE:
            if (
                not isinstance(gate, Gate)
                or not isinstance(gate.target, UUID)
                or not gate.target.int
            ):
                return replace(base, reason="eligibility_required")
            try:
                proof = gate.reload(viewer.subject, gate.target, action)
            except PermissionDenied:
                return replace(base, reason="ineligible")
            if (
                not isinstance(proof, Eligibility)
                or proof.subject != viewer.subject
                or proof.resource != resource
                or proof.action != action
                or proof.target != gate.target
                or proof.audience != viewer.audience
                or timezone.is_naive(proof.expires_at)
                or proof.expires_at <= timezone.now()
            ):
                return replace(base, reason="ineligible")
            base = replace(
                base, expires_at=earliest(deadline, proof.expires_at), target=gate.target
            )
        early = phase == "premium" and item.visibility == Visibility.PUBLIC
        if action == Action.EARLY and not early:
            return replace(base, reason="outside_early_window")
        decision = _benefit(base, viewer.subject, item, tenant, at)
        if early and decision.allowed:
            early_right = _benefit(
                replace(base, action=Action.EARLY), viewer.subject, item, tenant, at
            )
            if not early_right.allowed:
                return replace(base, reason="early_access_required")
            return replace(
                decision,
                reason="early_access",
                expires_at=earliest(
                    decision.expires_at, early_right.expires_at, item.public_available_at
                ),
            )
        return decision
