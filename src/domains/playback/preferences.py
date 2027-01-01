"""Durable playback defaults. Sleep timers and temporary effects stay with the player."""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q

from domains.commerce.authority import current_scope
from domains.commerce.models import Action
from domains.commerce.policy import AccessPolicy, Listener, Resource

from .authority import episode_for, history, integer
from .models import ListenerHistory, PlaybackPreference


@dataclass(frozen=True)
class Settings:
    rate_milli: int = 1000
    rewind_seconds: int = 15
    forward_seconds: int = 30


def resolve(owner: ListenerHistory, show: UUID) -> Settings:
    row = (
        PlaybackPreference.objects.filter(Q(show_id=show) | Q(show=None), history=owner)
        .order_by("show_id")
        .first()
    )
    if row:
        return Settings(row.rate_milli, row.rewind_seconds, row.forward_seconds)
    return Settings()


@transaction.atomic
def configure(listener: Listener, settings: Settings, *, for_episode: UUID | None = None) -> None:
    if not isinstance(listener, Listener):
        raise PermissionDenied
    integer(settings.rate_milli, 500, 3000)
    integer(settings.rewind_seconds, 5, 120)
    integer(settings.forward_seconds, 5, 120)
    owner = history(listener)
    show = None
    if for_episode is not None:
        item = episode_for(for_episode)
        resource = Resource(current_scope(item.show)[0], item.show_id, item.pk)
        if not AccessPolicy.evaluate(listener, resource, Action.METADATA).allowed:
            raise PermissionDenied
        show = item.show
    PlaybackPreference.objects.update_or_create(
        history=owner,
        show=show,
        defaults={
            "rate_milli": settings.rate_milli,
            "rewind_seconds": settings.rewind_seconds,
            "forward_seconds": settings.forward_seconds,
        },
    )
