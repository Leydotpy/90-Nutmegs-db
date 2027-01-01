"""Server-side application boundary. Listener identity, eligibility and edge are trusted inputs."""

from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from rest_framework import serializers

from domains.commerce.models import Action, Subscription
from domains.commerce.policy import AccessPolicy, Gate, Listener, Resource
from domains.commerce.products import check_release
from domains.content import services as catalogue
from domains.content.commands import Editor, Schedule
from domains.content.models import PublicationAudit
from domains.creators.models import Decision, Review
from domains.media.delivery import Permit, ProtectedEdge, protected_url


def release_platform(
    editor: Editor,
    target: catalogue.Target,
    *,
    rights_ticket: UUID,
    schedule: Schedule | None = None,
) -> catalogue.Item:
    return catalogue.release(
        editor, target, rights_ticket=rights_ticket, schedule=schedule, check_plan=check_release
    )


@transaction.atomic
def memberships(viewer: Listener, *, after: UUID | None = None, limit: int = 20) -> dict:
    viewer.current("listener.membership")
    if type(limit) is not int or not 1 <= limit <= 50:
        raise serializers.ValidationError({"limit": ["Invalid page size."]})
    rows = Subscription.objects.select_related("price__plan").filter(user_id=viewer.subject)
    if after:
        rows = rows.filter(pk__gt=after)
    page = list(rows.order_by("pk")[: limit + 1])
    return {
        "results": [
            {
                "id": row.id,
                "plan": row.price.plan.code,
                "price": row.price.code,
                "amount_minor": row.price.amount_minor,
                "currency": row.price.currency,
                "interval": row.price.interval,
                "status": row.status,
                "period_start": row.start,
                "period_end": row.end,
                "grace_until": row.grace_until,
                "cancel_at_end": row.cancel_at_end,
            }
            for row in page[:limit]
        ],
        "after": page[limit - 1].id if len(page) > limit else None,
    }


def access(
    viewer: Listener | None, resource: Resource, action: Action, *, gate: Gate | None = None
) -> dict:
    result = AccessPolicy.evaluate(viewer, resource, action, gate=gate)
    return {
        "allowed": result.allowed,
        "reason": result.reason,
        "required_plan": result.required_plan,
        "preview_allowed": result.preview_allowed,
    }


def _original(resource: Resource, revision: int) -> UUID | None:
    if resource.tenant is None:
        return None
    # A producer may upload many masters. Only the reviewed master can supply a rendition.
    release = PublicationAudit.objects.filter(
        revision__show_id=resource.show,
        revision__object_id=resource.episode,
        revision__kind="episode",
        revision__version=revision,
        action__in=["publish", "release_due"],
    ).first()
    if not release:
        raise PermissionDenied
    draft = revision - (2 if release.action == "release_due" else 1)
    result = (
        Review.objects.filter(
            draft__show_id=resource.show,
            draft__object_id=resource.episode,
            draft__kind="episode",
            draft__version=draft,
            decision=Decision.APPROVED,
            rights_ticket=release.rights_ticket,
        )
        .values_list("registration_id", flat=True)
        .first()
    )
    if not result:
        raise PermissionDenied
    return result


def delivery(
    viewer: Listener | None,
    resource: Resource,
    body: dict,
    *,
    edge: ProtectedEdge | None = None,
    gate: Gate | None = None,
) -> dict:
    if not isinstance(body, dict) or set(body) != {"action", "version"}:
        raise serializers.ValidationError({"non_field_errors": ["Supply only action and version."]})
    try:
        action = Action(body["action"])
        version = serializers.UUIDField().run_validation(body["version"])
    except ValueError, TypeError:
        raise PermissionDenied from None

    def authorize() -> Permit:
        decision = AccessPolicy.evaluate(viewer, resource, action, gate=gate)
        if not decision.allowed:
            raise PermissionDenied
        return Permit(
            resource.tenant,
            resource.show,
            resource.episode,
            decision.revision,
            decision.generation,
            viewer.subject if viewer else None,
            viewer.audience if viewer else "public-preview",
            action.value,
            decision.expires_at,
            decision.entitlement or decision.subscription,
            _original(resource, decision.revision),
            decision.preview_ms,
            decision.target,
            decision.reason == "early_access",
        )

    signed = protected_url(
        version, action.value, show=resource.show, authorize=authorize, edge=edge
    )
    return {
        "url": signed.url,
        "expires_at": signed.request.expires_at,
        "headers": {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"},
    }
