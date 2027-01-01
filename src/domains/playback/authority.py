"""Trusted local lookups only. Guest and device bindings never come from the playback body."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from domains.commerce.authority import current_scope
from domains.commerce.models import Action
from domains.commerce.policy import AccessPolicy, Gate, Listener, Resource
from domains.content.models import Episode

from .models import MAX_MS, ListenerHistory, PlaybackDevice, PlaybackProgress


def identifier(value: UUID) -> None:
    if not isinstance(value, UUID) or not value.int:
        raise ValidationError("Invalid identifier.")


def integer(value: int, low: int = 0, high: int = MAX_MS) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValidationError("Invalid playback value.")


@dataclass(frozen=True)
class Binding:
    """Server-local opaque ID for the DJ-06F reference, never the guest credential."""

    guest: UUID
    owner: UUID | None
    expires: datetime


@dataclass(frozen=True)
class Guest:
    guest: UUID
    reload: Callable[[UUID], Binding | None]

    def current(self, owner: UUID | None = None) -> Binding:
        identifier(self.guest)
        proof = self.reload(self.guest)
        now = timezone.now()
        if (
            not isinstance(proof, Binding)
            or proof.guest != self.guest
            or proof.owner != owner
            or timezone.is_naive(proof.expires)
            or not now < proof.expires <= now + timedelta(days=7)
        ):
            raise PermissionDenied
        return proof


@dataclass(frozen=True)
class Descriptor:
    """A verified programme mapping and independent DJ-12 eligibility resolver."""

    resource: Resource
    gate: Gate
    epoch: UUID
    revision: int
    offset_ms: int
    duration_ms: int
    expires: datetime


@dataclass(frozen=True)
class Player:
    viewer: Listener | Guest
    installation: UUID
    describe: Callable[[UUID], Descriptor | None] | None = None


def history(viewer: Listener | Guest) -> ListenerHistory:
    """Serialize all writes, including concurrent first starts and guest consumption."""
    histories = ListenerHistory.objects.select_for_update()
    if isinstance(viewer, Listener):
        viewer.current("listener.progress")
        return histories.get_or_create(user_id=viewer.subject)[0]
    if not isinstance(viewer, Guest):
        raise PermissionDenied
    proof = viewer.current()
    row, _ = histories.get_or_create(guest=proof.guest, defaults={"expires_at": proof.expires})
    if row.merged_into_id or row.expires_at != proof.expires or proof.expires <= timezone.now():
        raise PermissionDenied
    return row


def readable(player: Player) -> ListenerHistory | None:
    """A new installation may inspect its owner's state before requesting a transfer."""
    identifier(player.installation)
    histories = ListenerHistory.objects.select_for_update()
    viewer = player.viewer
    if isinstance(viewer, Listener):
        viewer.current("listener.progress")
        row = histories.filter(user_id=viewer.subject).first()
    elif isinstance(viewer, Guest):
        proof = viewer.current()
        row = histories.filter(guest=proof.guest).first()
        if row and (
            row.merged_into_id or row.expires_at != proof.expires or proof.expires <= timezone.now()
        ):
            raise PermissionDenied
    else:
        raise PermissionDenied
    if (
        row
        and PlaybackDevice.objects.filter(
            history=row, installation=player.installation, revoked_at__isnull=False
        ).exists()
    ):
        raise PermissionDenied
    return row


@dataclass(frozen=True)
class Timeline:
    tenant: UUID | None
    generation: int | None
    episode_version: int
    duration_ms: int
    epoch: UUID | None = None
    mapping_revision: int | None = None
    offset_ms: int = 0

    @classmethod
    def saved(cls, progress: PlaybackProgress) -> "Timeline":
        return cls(
            progress.tenant,
            progress.generation,
            progress.episode_version,
            progress.duration_ms,
            progress.epoch,
            progress.mapping_revision,
            progress.offset_ms,
        )


def episode_for(episode: UUID) -> Episode:
    identifier(episode)
    item = Episode.objects.select_related("show").filter(pk=episode).first()
    if not item:
        raise PermissionDenied
    return item


def authorize(player: Player, item: Episode, programme: UUID | None) -> Timeline:
    """Use the same release, commercial and grant policy on start, transfer and refresh."""
    tenant, generation = current_scope(item.show)
    resource = Resource(tenant, item.show_id, item.pk)
    listener = player.viewer if isinstance(player.viewer, Listener) else None
    mapping = None
    if programme is not None:
        identifier(programme)
        if player.describe is None or not listener:
            raise PermissionDenied
        mapping = player.describe(programme)
        if (
            not isinstance(mapping, Descriptor)
            or mapping.resource != resource
            or not isinstance(mapping.gate, Gate)
            or mapping.gate.target != programme
            or timezone.is_naive(mapping.expires)
            or mapping.expires <= timezone.now()
        ):
            raise PermissionDenied
        identifier(mapping.epoch)
        integer(mapping.revision, 1)
        integer(mapping.duration_ms, 1)
        integer(mapping.offset_ms, 0, MAX_MS - mapping.duration_ms)
    decision = AccessPolicy.evaluate(
        listener,
        resource,
        Action.LIVE if mapping else Action.STREAM,
        gate=mapping.gate if mapping else None,
    )
    if (
        not decision.allowed
        or decision.revision != item.version
        or decision.generation != generation
        or (decision.expires_at is not None and decision.expires_at <= timezone.now())
    ):
        raise PermissionDenied
    if mapping:
        if mapping.expires <= timezone.now():
            raise PermissionDenied
        return Timeline(
            tenant,
            generation,
            item.version,
            mapping.duration_ms,
            mapping.epoch,
            mapping.revision,
            mapping.offset_ms,
        )
    if not item.duration_ms or item.duration_ms > MAX_MS:
        raise PermissionDenied
    return Timeline(tenant, generation, item.version, item.duration_ms)
