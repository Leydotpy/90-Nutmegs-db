"""Single active lease per owner. The progress row is the only position store."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from domains.content.commands import Conflict

from .authority import (
    Player,
    Timeline,
    authorize,
    episode_for,
    history,
    identifier,
    integer,
    readable,
)
from .models import OPEN, ListenerHistory, ListeningSession, PlaybackDevice, PlaybackProgress, State
from .preferences import resolve

LEASE = timedelta(minutes=10)
HEARTBEAT = timedelta(seconds=15)


class Event(StrEnum):
    HEARTBEAT = "heartbeat"
    PAUSE = "pause"
    RESUME = "resume"
    SEEK = "seek"
    RESTART = "restart"
    CLOSE = "close"
    COMPLETE = "complete"


@dataclass(frozen=True)
class Version:
    session: UUID
    version: int


@dataclass(frozen=True)
class Snapshot:
    session: UUID
    device: UUID
    episode: UUID
    state: str
    sequence: int
    version: int
    position_ms: int
    duration_ms: int
    rate_milli: int
    expires_at: datetime
    programme: UUID | None
    epoch: UUID | None
    mapping_revision: int | None
    programme_ms: int | None

    @property
    def token(self) -> Version:
        return Version(self.session, self.version)


def _snapshot(session: ListeningSession) -> Snapshot:
    progress = session.progress
    return Snapshot(
        session.pk,
        session.device_id,
        progress.episode_id,
        session.state,
        session.sequence,
        session.version,
        progress.position_ms,
        progress.duration_ms,
        session.rate_milli,
        session.expires_at,
        progress.programme,
        progress.epoch,
        progress.mapping_revision,
        progress.offset_ms + progress.position_ms if progress.programme else None,
    )


def _hash(*values: object) -> str:
    return hashlib.sha256(json.dumps(values, default=str).encode()).hexdigest()


def changed(owner: ListenerHistory) -> None:
    owner.revision += 1
    owner.save(update_fields=["revision"])


def _device(owner: ListenerHistory, installation: UUID, *, register: bool) -> PlaybackDevice:
    identifier(installation)
    devices = PlaybackDevice.objects.filter(history=owner)
    device = devices.filter(installation=installation).first()
    if not device and register:
        if devices.filter(revoked_at=None).count() >= 20:
            raise Conflict("device_limit")
        return PlaybackDevice.objects.create(history=owner, installation=installation)
    if not device or device.revoked_at:
        raise PermissionDenied
    return device


def _stop(session: ListeningSession) -> None:
    session.state = State.STOPPED
    session.version += 1
    session.save(update_fields=["state", "version"])


@transaction.atomic
def devices(player: Player) -> list[dict]:
    """At most twenty current devices. Never expose the installation binding."""
    owner = readable(player)
    if not owner:
        return []
    rows = (
        PlaybackDevice.objects.filter(history=owner, revoked_at=None)
        .annotate(last_seen=Max("listeningsession__last_active_at"))
        .order_by("-created_at", "id")[:20]
    )
    return [
        {
            "id": row.pk,
            "current": row.installation == player.installation,
            "registered_at": row.created_at,
            "last_active_at": row.last_seen,
        }
        for row in rows
    ]


@transaction.atomic
def revoke(player: Player, device: UUID) -> None:
    identifier(device)
    owner = history(player.viewer)
    _device(owner, player.installation, register=False)
    target = PlaybackDevice.objects.filter(pk=device, history=owner).first()
    if not target:
        raise PermissionDenied
    if not target.revoked_at:
        active = ListeningSession.objects.filter(device=target, state__in=OPEN).first()
        if active:
            _stop(active)
        target.revoked_at = timezone.now()
        target.save(update_fields=["revoked_at"])


def _check(session: ListeningSession, player: Player) -> None:
    progress = session.progress
    if authorize(player, progress.episode, progress.programme) != Timeline.saved(progress):
        raise Conflict("timeline_changed")


def _reset(progress: PlaybackProgress, now: datetime) -> None:
    progress.position_ms = 0
    progress.completed_at = None
    progress.play_count += 1
    progress.started_at = now


@transaction.atomic
def start(
    player: Player,
    episode: UUID,
    *,
    key: UUID,
    previous: Version | None = None,
    restart: bool = False,
    rate_milli: int | None = None,
    programme: UUID | None = None,
) -> Snapshot:
    identifier(key)
    if type(restart) is not bool:
        raise ValidationError("Invalid restart.")
    if rate_milli is not None:
        integer(rate_milli, 500, 3000)
    if previous:
        identifier(previous.session)
        integer(previous.version, 1)
    owner = history(player.viewer)
    device = _device(owner, player.installation, register=True)
    item = episode_for(episode)
    basis = authorize(player, item, programme)
    intent = _hash(
        device.pk, episode, programme, restart, rate_milli, asdict(previous) if previous else None
    )
    sessions = ListeningSession.objects.filter(history=owner)
    prior = sessions.select_related("progress").filter(key=key).first()
    now = timezone.now()
    if prior:
        if prior.request_hash != intent:
            raise Conflict("idempotency_conflict")
        if prior.state not in OPEN or prior.expires_at <= now:
            raise Conflict("session_ended")
        if Timeline.saved(prior.progress) != basis:
            raise Conflict("timeline_changed")
        return _snapshot(prior)

    current = sessions.filter(state__in=OPEN).first()
    if previous and (not current or Version(current.id, current.version) != previous):
        raise Conflict("stale_version")
    if current:
        if not previous and current.expires_at > now:
            raise Conflict("precondition_required")
        _stop(current)

    if owner.guest and PlaybackProgress.objects.filter(history=owner).count() >= 50:
        if not PlaybackProgress.objects.filter(
            history=owner, episode=item, programme=programme
        ).exists():
            raise Conflict("guest_limit")
    progress, created = PlaybackProgress.objects.get_or_create(
        history=owner,
        episode=item,
        programme=programme,
        defaults=asdict(basis),
    )
    if not created:
        if Timeline.saved(progress) != basis:
            if (
                programme is not None
                and progress.epoch == basis.epoch
                and (basis.mapping_revision or 0) <= (progress.mapping_revision or 0)
            ):
                raise Conflict("stale_mapping")
            if not restart:
                raise Conflict("timeline_changed")
            for field, value in asdict(basis).items():
                setattr(progress, field, value)
        if restart:
            _reset(progress, now)
        elif progress.completed_at:
            raise Conflict("restart_required")
        progress.last_played_at = now
        progress.version += 1
        progress.save()
    rate = rate_milli or resolve(owner, item.show_id).rate_milli
    session = ListeningSession.objects.create(
        history=owner,
        device=device,
        progress=progress,
        key=key,
        request_hash=intent,
        rate_milli=rate,
        expires_at=now + LEASE,
    )
    changed(owner)
    return _snapshot(session)


@transaction.atomic
def active(player: Player) -> Snapshot | None:
    """The owner may inspect the current lease in order to request an explicit handoff."""
    owner = readable(player)
    if not owner:
        return None
    session = (
        ListeningSession.objects.select_related("progress__episode__show")
        .filter(
            history=owner, state__in=OPEN, expires_at__gt=timezone.now(), device__revoked_at=None
        )
        .first()
    )
    if not session:
        return None
    _check(session, player)
    return _snapshot(session)


def _move(session: ListeningSession, event: Event, position: int, now: datetime) -> None:
    progress = session.progress
    integer(position, 0, progress.duration_ms)
    if event not in (Event.SEEK, Event.RESTART) and position < progress.position_ms:
        raise Conflict("implicit_rewind")
    if event == Event.RESTART:
        if position:
            raise ValidationError("Restart requires position zero.")
        _reset(progress, now)
        session.state = State.PLAYING
    elif event == Event.COMPLETE:
        if position * 100 < progress.duration_ms * 95:
            raise Conflict("completion_threshold")
        session.state = State.ENDED
        progress.completed_at = now
    elif event == Event.CLOSE:
        session.state = State.STOPPED
    elif event == Event.RESUME:
        if session.state != State.PAUSED or position != progress.position_ms:
            raise Conflict("invalid_transition")
        session.state = State.PLAYING
    elif event == Event.PAUSE:
        if session.state != State.PLAYING:
            raise Conflict("invalid_transition")
        session.state = State.PAUSED
    elif event == Event.HEARTBEAT:
        if session.state != State.PLAYING:
            raise Conflict("invalid_transition")
        if now - session.last_active_at < HEARTBEAT:
            raise Conflict("checkpoint_too_soon")
    progress.position_ms = position
    progress.last_played_at = now
    progress.version += 1
    progress.save()


@transaction.atomic
def checkpoint(
    player: Player,
    episode: UUID,
    expected: Version,
    sequence: int,
    event: Event,
    position_ms: int,
) -> Snapshot:
    identifier(episode)
    identifier(expected.session)
    integer(expected.version, 1)
    integer(sequence, 1)
    integer(position_ms)
    if not isinstance(event, Event):
        raise ValidationError("Unknown playback event.")
    owner = history(player.viewer)
    device = _device(owner, player.installation, register=False)
    session = (
        ListeningSession.objects.select_related("progress__episode__show")
        .filter(pk=expected.session, history=owner, device=device, progress__episode_id=episode)
        .first()
    )
    if not session:
        raise PermissionDenied
    _check(session, player)
    now = timezone.now()
    if session.expires_at <= now:
        raise Conflict("session_expired")
    digest = _hash(expected.version, sequence, event, position_ms)
    if session.last_hash == digest and session.version == expected.version + 1:
        if session.state in OPEN or session.progress.last_played_at == session.last_active_at:
            return _snapshot(session)
    if session.version != expected.version or session.sequence + 1 != sequence:
        raise Conflict("stale_version")
    if session.state not in OPEN:
        raise Conflict("session_ended")
    _move(session, event, position_ms, now)
    session.sequence = sequence
    session.version += 1
    session.last_hash = digest
    session.last_active_at = now
    session.expires_at = now + LEASE
    session.save()
    changed(owner)
    return _snapshot(session)
