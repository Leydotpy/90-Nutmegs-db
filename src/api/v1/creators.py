"""Studio v1 application interface. Route activation requires the qualified access adapter."""

import re
from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from django.core.exceptions import ValidationError
from rest_framework import serializers

from domains.content.commands import Conflict, Schedule
from domains.content.services import Target
from domains.creators import editorial, networks, selectors, teams
from domains.creators.authority import Studio
from domains.creators.models import Decision, Role


def etag(resource: UUID, version: int) -> str:
    return f'"{resource}.{version}"'


def version(resource: UUID, if_match: str | None) -> int:
    if not if_match:
        raise Conflict("precondition_required")
    match = re.fullmatch(rf'"{resource}\.([1-9][0-9]{{0,18}})"', if_match)
    if not match:
        raise Conflict("stale_version")
    return int(match.group(1))


class Input(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - self.fields.keys():
            raise serializers.ValidationError({"non_field_errors": ["Unknown input fields."]})
        return super().to_internal_value(data)


class Invite(Input):
    recipient = serializers.UUIDField()
    role = serializers.ChoiceField(choices=Role.choices)


class Verdict(Input):
    decision = serializers.ChoiceField(
        choices=(Decision.APPROVED, Decision.REJECTED, Decision.REVOKED)
    )
    rights_ticket = serializers.UUIDField(required=False)


class Release(Input):
    review = serializers.UUIDField()
    when = serializers.CharField(max_length=40, required=False)
    zone = serializers.CharField(max_length=64, required=False)


def invite(studio: Studio, tenant: UUID, body: dict, *, key: UUID) -> dict:
    data = Invite(data=body)
    data.is_valid(raise_exception=True)
    invitation = teams.invite(studio, tenant, key=key, **data.validated_data)
    return {"id": invitation.pk, "role": invitation.role, "expires_at": invitation.expires_at}


def accept(studio: Studio, tenant: UUID, invitation: UUID) -> dict:
    member = teams.accept(studio, tenant, invitation)
    return {"id": member.pk, "role": member.role, "etag": etag(member.pk, member.version)}


def transfer(
    studio: Studio, tenant: UUID, show: UUID, destination: UUID, *, if_match: str | None, key: UUID
) -> dict:
    request = networks.propose(studio, tenant, show, version(show, if_match), destination, key=key)
    return {"id": request.pk, "show": show, "expires_at": request.expires_at}


def accept_transfer(
    studio: Studio, tenant: UUID, request: UUID, show: UUID, *, if_match: str | None
) -> dict:
    owner = networks.accept_transfer(studio, tenant, request, show, version(show, if_match))
    return {"id": show, "stewardship_etag": etag(show, owner.version)}


def shows(
    studio: Studio,
    tenant: UUID,
    *,
    network: UUID | None = None,
    after: UUID | None = None,
    limit: int = 20,
) -> dict:
    page = selectors.shows(studio, tenant, network=network, after=after, limit=limit)
    return {
        "results": [
            {**asdict(row), "stewardship_etag": etag(row.id, row.stewardship_version)}
            for row in page.results
        ],
        "after": page.after,
    }


def episode(studio: Studio, tenant: UUID, show: UUID, episode_id: UUID) -> dict:
    item = selectors.episode(studio, tenant, show, episode_id)
    return {
        "id": item.pk,
        "title": item.title,
        "description": item.description,
        "status": item.status,
        "etag": etag(item.pk, item.version),
    }


def submit(
    studio: Studio,
    tenant: UUID,
    target: Target,
    asset_version: UUID | None,
    *,
    if_match: str | None,
    key: UUID,
) -> dict:
    _check_target(target, if_match)
    review = editorial.submit(studio, tenant, target, asset_version=asset_version, key=key)
    return {"id": review.pk, "decision": review.decision, "etag": etag(review.pk, review.version)}


def decide(
    studio: Studio, tenant: UUID, target: Target, review: UUID, body: dict, *, if_match: str | None
) -> dict:
    data = Verdict(data=body)
    data.is_valid(raise_exception=True)
    row = editorial.decide(
        studio, tenant, target, review, version(review, if_match), **data.validated_data
    )
    return {"id": row.pk, "decision": row.decision, "etag": etag(row.pk, row.version)}


def _check_target(target: Target, if_match: str | None) -> None:
    if version(target.object_id, if_match) != target.version:
        raise Conflict("stale_version")


def publish(
    studio: Studio, tenant: UUID, target: Target, body: dict, *, if_match: str | None
) -> dict:
    _check_target(target, if_match)
    data = Release(data=body)
    data.is_valid(raise_exception=True)
    values = data.validated_data
    schedule = None
    if "when" in values or "zone" in values:
        try:
            schedule = Schedule(datetime.fromisoformat(values["when"]), values["zone"])
        except KeyError, ValueError:
            raise ValidationError("Supply an offset timestamp and its zone.") from None
    item = editorial.publish(studio, tenant, target, values["review"], schedule=schedule)
    return {"id": item.pk, "status": item.status, "etag": etag(item.pk, item.version)}


def invitations(studio: Studio, *, after: UUID | None = None) -> list[dict]:
    return [
        {
            "id": row.id,
            "organization": row.organization_id,
            "name": row.organization.name,
            "role": row.role,
            "expires_at": row.expires_at,
        }
        for row in selectors.invitations(studio, after=after)
    ]


def transfers(studio: Studio, tenant: UUID, *, after: UUID | None = None) -> list[dict]:
    return [
        {
            "id": row.id,
            "source": row.origin.name,
            "show": row.show_id,
            "stewardship_etag": etag(row.show_id, row.version),
            "expires_at": row.expires_at,
        }
        for row in selectors.transfers(studio, tenant, after=after)
    ]
