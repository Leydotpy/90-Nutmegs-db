"""Explicit benefits and qualifying products, independent of names, ranks and taxonomy."""

from dataclasses import asdict, dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.models import Episode, State, Visibility
from domains.content.services import Target
from domains.creators.models import Network, NetworkShow

from .authority import Operator, current_scope, lock_scope
from .models import EXPONENTS, Action, EpisodePlanRule, Interval, Plan, PlanBenefit, Price
from .records import Receipt, code, mutation


@dataclass(frozen=True)
class Benefit:
    action: Action
    show: UUID | None = None
    network: UUID | None = None


def scope(show: UUID, generation: int | None) -> Q:
    direct = Q(show_id=show, stewardship_version=generation)
    if generation is None:
        return direct
    links = NetworkShow.objects.filter(stewardship_id=show).values("network_id")
    return direct | Q(network_id__in=links)


def _plan(operator: Operator, pk: UUID) -> Plan:
    result = (
        Plan.objects.select_for_update().filter(Q(organization_id=operator.tenant), pk=pk).first()
    )
    if not result:
        raise PermissionDenied
    return result


@mutation()
def offer(
    operator: Operator,
    product: str,
    name: str,
    benefits: tuple[Benefit, ...],
    *,
    includes: UUID | None = None,
    key: UUID,
) -> Plan:
    if not name.strip() or len(name) > 100 or not 1 <= len(benefits) <= 100:
        raise ValidationError("Invalid product.")
    if len(set(benefits)) != len(benefits) or any(
        b.action not in Action.values or (b.show is None) == (b.network is None) for b in benefits
    ):
        raise ValidationError("Each benefit must have one distinct scope and action.")
    versions = {
        show: lock_scope(operator.tenant, show)
        for show in sorted({b.show for b in benefits if b.show is not None})
    }
    receipt = Receipt(operator.check(), operator.tenant, key, "plan.create")
    networks = {b.network for b in benefits if b.network is not None}
    if networks and (
        operator.tenant is None
        or Network.objects.filter(organization_id=operator.tenant, pk__in=networks).count()
        != len(networks)
    ):
        raise PermissionDenied
    previous, digest = receipt.find(
        product, name, includes, [asdict(b) for b in benefits], list(versions.items())
    )
    if previous:
        return _plan(operator, previous)
    if includes is not None and _plan(operator, includes).retired_at:
        raise Conflict("product_retired")
    row = Plan.objects.create(
        code=code(product), name=name.strip(), organization_id=operator.tenant, includes_id=includes
    )
    PlanBenefit.objects.bulk_create(
        [
            PlanBenefit(
                plan=row,
                action=b.action,
                network_id=b.network,
                show_id=b.show,
                stewardship_version=versions[b.show] if b.show else None,
            )
            for b in benefits
        ]
    )
    receipt.save(row.id, digest)
    return row


@mutation()
def price(
    operator: Operator,
    plan: UUID,
    reference: str,
    amount_minor: int,
    currency: str,
    interval: Interval,
    *,
    key: UUID,
) -> Price:
    receipt = Receipt(operator.check(), operator.tenant, key, "price.create")
    if (
        type(amount_minor) is not int
        or not 0 <= amount_minor <= 2**63 - 1
        or currency not in EXPONENTS
        or interval not in Interval.values
    ):
        raise ValidationError("Invalid price terms.")
    parent = _plan(operator, plan)
    previous, digest = receipt.find(plan, reference, amount_minor, currency, interval)
    if previous:
        return Price.objects.get(pk=previous, plan=parent)
    if parent.retired_at:
        raise Conflict("product_retired")
    row = Price.objects.create(
        code=code(reference),
        plan=parent,
        amount_minor=amount_minor,
        currency=currency,
        interval=interval,
    )
    receipt.save(row.id, digest)
    return row


@mutation()
def retire(operator: Operator, plan: UUID, *, key: UUID, price_id: UUID | None = None) -> None:
    receipt = Receipt(operator.check(), operator.tenant, key, "product.retire")
    parent = _plan(operator, plan)
    previous, digest = receipt.find(plan, price_id)
    if previous:
        return
    row: Plan | Price = parent
    if price_id is not None:
        child = Price.objects.select_for_update().filter(pk=price_id, plan=parent).first()
        if not child:
            raise PermissionDenied
        row = child
    if row.retired_at:
        raise Conflict("product_retired")
    row.retired_at = timezone.now()
    row.save(update_fields=["retired_at"])
    receipt.save(row.pk, digest, version=2)


def _covers(plan: Plan, episode: Episode, generation: int | None) -> bool:
    return plan.benefits.filter(scope(episode.show_id, generation), action=Action.STREAM).exists()


@mutation()
def require_plan(operator: Operator, target: Target, plan: UUID, *, key: UUID) -> None:
    generation = lock_scope(operator.tenant, target.show_id)
    receipt = Receipt(operator.check(), operator.tenant, key, "episode.require_plan")
    previous, digest = receipt.find(asdict(target), plan, generation)
    if previous:
        return
    item = (
        Episode.objects.select_for_update()
        .filter(pk=target.object_id, show_id=target.show_id)
        .first()
    )
    if target.kind != "episode" or not item:
        raise PermissionDenied
    if (
        item.status != State.DRAFT
        or item.visibility != Visibility.PLAN
        or item.version != target.version
    ):
        raise Conflict("plan_draft_required")
    product = _plan(operator, plan)
    if product.retired_at or not _covers(product, item, generation):
        raise Conflict("plan_rule_unavailable")
    if EpisodePlanRule.objects.filter(episode=item, draft_version__gte=item.version).exists():
        raise Conflict("edit_draft_first")
    EpisodePlanRule.objects.update_or_create(
        episode=item,
        defaults={
            "plan": product,
            "draft_version": item.version,
            "stewardship_version": generation,
        },
    )
    receipt.save(item.id, digest, version=item.version)


def check_release(item: Episode) -> None:
    """Publication callback after locking show, authority and the exact draft or schedule."""
    tenant, generation = current_scope(item.show)
    rule = (
        EpisodePlanRule.objects.select_for_update()
        .select_related("plan")
        .filter(
            Q(plan__organization_id=tenant),
            episode=item,
            stewardship_version=generation,
            plan__retired_at=None,
            draft_version=item.version - int(item.status == State.SCHEDULED),
        )
        .first()
    )
    if not rule or not _covers(rule.plan, item, generation):
        raise Conflict("plan_rule_unavailable")
