"""All writers lock the show, check the editor and then lock the selected child."""

import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from .commands import (
    Conflict,
    Draft,
    Editor,
    EpisodeDraft,
    Mandate,
    OrganizationEditor,
    Recheck,
    Schedule,
    SeasonDraft,
    ShowDraft,
    authorize,
)
from .models import (
    Entry,
    Episode,
    Ownership,
    PublicationAudit,
    PublicationIntent,
    PublicationRevision,
    Season,
    Show,
    State,
    Visibility,
)

type Item = Show | Season | Episode


@dataclass(frozen=True)
class Target:
    show_id: UUID
    kind: str
    object_id: UUID
    version: int

    @classmethod
    def of(cls, item: Entry) -> "Target":
        show_id = item.show_id if isinstance(item, (Season, Episode)) else item.id
        return cls(show_id, type(item).__name__.lower(), item.id, item.version)


def _digest(data: object) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def _snapshot(item: Item) -> str:
    return _digest({f.attname: f.value_from_object(item) for f in item._meta.concrete_fields})


def _scope(editor: Editor, show_id: UUID | None, purpose: str) -> Ownership:
    if not isinstance(editor, OrganizationEditor):
        return Ownership.PLATFORM
    if editor.show_id != show_id or editor.purpose != purpose:
        raise PermissionDenied
    return Ownership.ORGANIZATION


def _show(pk: UUID, ownership: Ownership = Ownership.PLATFORM) -> Show:
    show = Show.objects.select_for_update().filter(pk=pk, ownership=ownership).first()
    if not show:
        raise PermissionDenied
    return show


def lock_item(show: Show, target: Target) -> Item:
    if show.pk != target.show_id:
        raise PermissionDenied
    if target.kind == "show" and show.pk == target.object_id:
        return show
    if target.kind == "season":
        season = Season.objects.select_for_update().filter(show=show, pk=target.object_id).first()
        if season:
            return season
    if target.kind == "episode":
        episode = Episode.objects.select_for_update().filter(show=show, pk=target.object_id).first()
        if episode:
            return episode
    raise PermissionDenied


@authorize()
def lock_link_target(target: Target, editor: Editor, *, media: bool = False) -> UUID:
    """Validate a related record inside its writer's transaction, including the parent."""
    if isinstance(editor, OrganizationEditor) and not media:
        raise PermissionDenied
    show = _show(target.show_id, _scope(editor, target.show_id, "media"))
    grant = editor()
    item = lock_item(show, target)
    if isinstance(item, Season) or State.ARCHIVED in (show.status, item.status):
        raise PermissionDenied
    if item.version != target.version:
        raise Conflict("stale_version")
    return grant.actor_id


@authorize()
def lock_retirement(target: Target, editor: Editor) -> UUID:
    """Permit withdrawal even after archival. No grant issuance uses this path."""
    show = _show(target.show_id, _scope(editor, target.show_id, "media"))
    grant = editor()
    item = lock_item(show, target)
    if isinstance(item, Season):
        raise PermissionDenied
    if item.version != target.version:
        raise Conflict("stale_version")
    return grant.actor_id


def _record(
    item: Item,
    editor: Mandate,
    action: str,
    *,
    ticket: UUID | None = None,
    key: UUID | None = None,
    intent: str = "",
) -> None:
    if action != "create":
        item.version += 1
    item.full_clean(validate_unique=False)
    item.save(force_insert=action == "create", force_update=action != "create")
    # Compare persisted values (not input offsets or pre-save field representations).
    item.refresh_from_db()
    revision = PublicationRevision.objects.create(
        **asdict(Target.of(item)), status=item.status, digest=_snapshot(item)
    )
    PublicationAudit.objects.create(
        revision=revision,
        action=action,
        correlation_id=uuid4(),
        rights_ticket=ticket,
        retry_key=key,
        request_digest=intent,
        **asdict(editor),
    )
    if action in {"publish", "release_due", "archive"}:
        PublicationIntent.objects.create(revision=revision)


def _validate(draft: Draft) -> None:
    if not draft.title.strip():
        raise ValidationError("Title required.")
    if isinstance(draft, EpisodeDraft):
        for stamp in (draft.premium_available_at, draft.public_available_at):
            if stamp is not None and timezone.is_naive(stamp):
                raise ValidationError("Release times must include an offset.")
        if (
            draft.season_id
            and not Season.objects.filter(pk=draft.season_id, show_id=draft.show_id).exists()
        ):
            raise PermissionDenied


@authorize()
@transaction.atomic
def create_platform(editor: Editor, draft: Draft, *, key: UUID) -> Item:
    """Create only in explicit platform scope. The editor resolver serializes actor retries."""
    if isinstance(editor, OrganizationEditor):
        raise PermissionDenied
    return _create(editor, draft, key)


@authorize()
@transaction.atomic
def create_organization(editor: OrganizationEditor, draft: Draft, *, key: UUID) -> Item:
    if not isinstance(editor, OrganizationEditor):
        raise PermissionDenied
    return _create(editor, draft, key)


def _create(editor: Editor, draft: Draft, key: UUID) -> Item:
    if not isinstance(key, UUID) or not key.int:
        raise ValidationError("Idempotency key required.")
    ownership = _scope(editor, None if isinstance(draft, ShowDraft) else draft.show_id, "create")
    if not isinstance(draft, ShowDraft):
        _show(draft.show_id, ownership)
    grant = editor()
    fields = asdict(draft)
    intent = _digest([type(draft).__name__, fields])
    if isinstance(editor, OrganizationEditor):
        intent = _digest([editor.tenant, intent])
    previous = (
        PublicationAudit.objects.select_related("revision")
        .filter(actor_id=grant.actor_id, retry_key=key)
        .first()
    )
    if previous:
        if previous.request_digest != intent:
            raise Conflict("idempotency_conflict")
        rev = previous.revision
        if rev.kind == "show":
            return Show.objects.get(pk=rev.show_id, ownership=ownership)
        target = Target(rev.show_id, rev.kind, rev.object_id, rev.version)
        return lock_item(_show(rev.show_id, ownership), target)

    _validate(draft)
    item: Item
    if isinstance(draft, ShowDraft):
        item = Show(ownership=ownership, **fields)
    elif isinstance(draft, SeasonDraft):
        item = Season(**fields)
    else:
        item = Episode(**fields)
    try:
        _record(item, grant, "create", key=key, intent=intent)
    except IntegrityError as exc:
        if getattr(exc.__cause__, "sqlstate", None) == "23505":
            raise Conflict("catalogue_conflict") from exc
        raise
    return item


def _edit(
    editor: Editor, target: Target, state: State, purpose: str = "publish"
) -> tuple[Show, Item, Mandate]:
    show = _show(target.show_id, _scope(editor, target.show_id, purpose))
    grant = editor()
    item = lock_item(show, target)
    if item.version != target.version:
        raise Conflict("stale_version")
    if item.status != state:
        raise Conflict("invalid_transition")
    return show, item, grant


@authorize()
@transaction.atomic
def replace_draft(editor: Editor, target: Target, draft: Draft) -> Item:
    _, item, grant = _edit(editor, target, State.DRAFT, "edit")
    if not (
        (isinstance(item, Show) and isinstance(draft, ShowDraft))
        or (isinstance(item, Season) and isinstance(draft, SeasonDraft))
        or (isinstance(item, Episode) and isinstance(draft, EpisodeDraft))
    ):
        raise Conflict("invalid_transition")
    _validate(draft)
    for field, value in asdict(draft).items():
        if field in {"slug", "show_id", "season_id"} and getattr(item, field) != value:
            raise PermissionDenied
        setattr(item, field, value)
    _record(item, grant, "edit")
    return item


def review_draft(show: Show, target: Target) -> tuple[Item, PublicationRevision]:
    """Load an exact draft snapshot after the caller has locked and authorized the show."""
    if show.pk != target.show_id:
        raise PermissionDenied
    item = lock_item(show, target)
    if item.version != target.version:
        raise Conflict("stale_version")
    if item.status != State.DRAFT:
        raise Conflict("invalid_transition")
    revision = PublicationRevision.objects.filter(
        **asdict(target), status=State.DRAFT, digest=_snapshot(item)
    ).first()
    if not revision:
        raise Conflict("revision_changed")
    return item, revision


type PlanCheck = Callable[[Episode], None]


def _eligible(show: Show, item: Item, check_plan: PlanCheck | None) -> None:
    if not isinstance(item, Show) and show.status != State.PUBLISHED:
        raise Conflict("parent_unpublished")
    if isinstance(item, Episode):
        if (
            item.season_id
            and not Season.objects.filter(
                pk=item.season_id, show=show, status=State.PUBLISHED
            ).exists()
        ):
            raise Conflict("parent_unpublished")
        if item.visibility == Visibility.PLAN:
            if check_plan is None:
                raise Conflict("plan_rule_unavailable")
            check_plan(item)


@authorize()
@transaction.atomic
def release(
    editor: Editor,
    target: Target,
    *,
    rights_ticket: UUID,
    schedule: Schedule | None = None,
    check_plan: PlanCheck | None = None,
) -> Item:
    """The authorized editor attests rights for this exact draft under a review ticket."""
    show, item, grant = _edit(editor, target, State.DRAFT)
    _eligible(show, item, check_plan)
    if not isinstance(rights_ticket, UUID) or not rights_ticket.int:
        raise ValidationError("Rights review required.")
    if schedule:
        item.status = State.SCHEDULED
        item.scheduled_for = schedule.instant()
        item.scheduled_zone = schedule.zone
    else:
        item.status = State.PUBLISHED
        item.published_at = timezone.now()
    _record(item, grant, "schedule" if schedule else "publish", ticket=rights_ticket)
    return item


def _clear_schedule(item: Item) -> None:
    item.scheduled_for = None
    item.scheduled_zone = ""


@authorize()
@transaction.atomic
def cancel(editor: Editor, target: Target) -> Item:
    _, item, grant = _edit(editor, target, State.SCHEDULED)
    _clear_schedule(item)
    item.status = State.DRAFT
    _record(item, grant, "cancel")
    return item


@authorize()
@transaction.atomic
def archive(editor: Editor, target: Target) -> Item:
    show, item, grant = _edit(editor, target, State.PUBLISHED)
    active = [State.SCHEDULED, State.PUBLISHED]
    if isinstance(item, Show) and (
        Season.objects.filter(show=show, status__in=active).exists()
        or Episode.objects.filter(show=show, status__in=active).exists()
    ):
        raise Conflict("active_children")
    if isinstance(item, Season) and Episode.objects.filter(season=item, status__in=active).exists():
        raise Conflict("active_children")
    item.status = State.ARCHIVED
    item.published_at = None
    _record(item, grant, "archive")
    return item


@authorize()
@transaction.atomic
def restore(editor: Editor, target: Target) -> Item:
    _, item, grant = _edit(editor, target, State.ARCHIVED)
    item.status = State.DRAFT
    _record(item, grant, "restore")
    return item


def due(batch_size: int = 50) -> Iterator[Target]:
    """Scan up to the tick time in bounded pages. A denied item cannot starve the next page."""
    if not 1 <= batch_size <= 100:
        raise ValueError("Use a batch of 1 to 100 items.")
    cutoff = timezone.now()
    for model in (Show, Season, Episode):
        rows = model.objects.filter(status=State.SCHEDULED, scheduled_for__lte=cutoff)
        fields = ["id", "scheduled_for", "version"]
        if model is not Show:
            fields.append("show_id")
        boundary = Q()
        while True:
            batch = list(
                rows.filter(boundary).only(*fields).order_by("scheduled_for", "id")[:batch_size]
            )
            for item in batch:
                yield Target.of(item)
            if len(batch) < batch_size:
                break
            last = batch[-1]
            boundary = Q(scheduled_for__gt=last.scheduled_for) | Q(
                scheduled_for=last.scheduled_for, pk__gt=last.pk
            )


@authorize()
@transaction.atomic
def release_due(
    target: Target,
    recheck: Recheck,
    *,
    organization: bool = False,
    check_plan: PlanCheck | None = None,
) -> bool:
    show = _show(target.show_id, Ownership.ORGANIZATION if organization else Ownership.PLATFORM)
    revision = (
        PublicationRevision.objects.select_related("publicationaudit")
        .filter(**asdict(target), status=State.SCHEDULED)
        .first()
    )
    if not revision:
        return False
    audit = revision.publicationaudit
    grant = Mandate(audit.actor_id, audit.appointment_id, audit.grant_id)
    if audit.action != "schedule" or not audit.rights_ticket:
        raise PermissionDenied
    # The show lock serializes every child writer, including cancellation and delivery.
    if target.kind == "show":
        current_version = show.version
    else:
        model = Season if target.kind == "season" else Episode
        current_version = model.objects.values_list("version", flat=True).get(pk=target.object_id)
    if current_version != target.version:
        return False
    recheck(grant)
    item = lock_item(show, target)
    if (
        item.version != target.version
        or item.status != State.SCHEDULED
        or not item.scheduled_for
        or item.scheduled_for > timezone.now()
    ):
        return False
    if revision.digest != _snapshot(item):
        raise Conflict("revision_changed")
    _eligible(show, item, check_plan)
    _clear_schedule(item)
    item.status = State.PUBLISHED
    item.published_at = timezone.now()
    _record(item, grant, "release_due", ticket=audit.rights_ticket)
    return True
