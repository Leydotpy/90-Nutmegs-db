"""Local verified editor bindings, canonical media and release checks."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db.models import QuerySet

from domains.commerce.authority import current_scope, lock_scope
from domains.content.commands import Conflict, Editor, Mandate
from domains.content.models import Episode, State
from domains.content.services import Target, lock_link_target
from domains.media.intents import PLATFORM
from domains.media.models import AssetVersion, Kind, Role
from domains.media.models import State as MediaState

from .models import Edition, Revision


@dataclass(frozen=True)
class StudioBinding:
    tenant: UUID
    confirm: Callable[[Target, UUID, bool], Mandate]


type Authority = Editor | StudioBinding


@dataclass(frozen=True)
class Context:
    actor: UUID
    episode: Episode
    source: AssetVersion
    tenant: UUID | None
    generation: int | None
    edition: Edition

    @property
    def duration(self) -> int:
        value = self.source.registration.variant.duration_ms
        if not value:
            raise Conflict("duration_mismatch")
        return value


def current_version(pk: UUID) -> bool:
    current = AssetVersion.objects.filter(pk=pk, state=MediaState.READY).first()
    return bool(
        current
        and not AssetVersion.objects.filter(
            asset_id=current.asset_id, revision__gt=current.revision, registration__isnull=False
        ).exists()
    )


def master(episode: Episode, tenant: UUID | None, source: UUID) -> AssetVersion:
    row = (
        AssetVersion.objects.select_for_update(of=("self",))
        .select_related("registration__variant")
        .filter(
            pk=source,
            asset__episode_id=episode.pk,
            asset__show_id=episode.show_id,
            asset__tenant_id=episode.show_id if tenant else PLATFORM,
            asset__source=None,
            asset__kind__in=(Kind.AUDIO, Kind.VIDEO),
            registration__variant__role=Role.MASTER,
            state=MediaState.READY,
        )
        .first()
    )
    if not row or not current_version(row.pk):
        raise PermissionDenied
    if not episode.duration_ms or episode.duration_ms != row.registration.variant.duration_ms:
        raise Conflict("duration_mismatch")
    return row


def context(editor: Authority, target: Target, source: UUID, *, publish: bool = False) -> Context:
    if target.kind != "episode":
        raise PermissionDenied
    tenant = None
    if isinstance(editor, StudioBinding):
        tenant = editor.tenant
        generation = lock_scope(tenant, target.show_id)
        actor = editor.confirm(target, source, publish).actor_id
    else:
        actor = lock_link_target(target, editor)
        generation = None
    episode = (
        Episode.objects.select_for_update(of=("self",))
        .select_related("show")
        .filter(pk=target.object_id, show_id=target.show_id)
        .first()
    )
    if not episode or State.ARCHIVED in (episode.status, episode.show.status):
        raise PermissionDenied
    if episode.version != target.version:
        raise Conflict("stale_version")
    if (tenant, generation) != current_scope(episode.show):
        raise PermissionDenied
    version = master(episode, tenant, source)
    edition, _ = Edition.objects.select_for_update().get_or_create(episode=episode)
    return Context(actor, episode, version, tenant, generation, edition)


def current_rows(ctx: Context) -> QuerySet[Revision]:
    return Revision.objects.filter(
        edition=ctx.edition,
        episode_version=ctx.episode.version,
        source=ctx.source,
        tenant=ctx.tenant,
        generation=ctx.generation,
    )
