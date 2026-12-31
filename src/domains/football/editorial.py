"""Reviewed corrections, squad history and links. All authority is resolved server-side."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from domains.content.commands import Editor as CatalogueEditor
from domains.content.services import Target, lock_link_target

from .facts import Conflict, Editor, checked_spelling, instant
from .imports import NEXT, TYPES, remember, save_change
from .models import (
    ContentFootballLink,
    EditorialCorrection,
    Entity,
    Fixture,
    Kind,
    MatchEvent,
    Person,
    Role,
    SquadMembership,
    Status,
    Team,
)


@dataclass(frozen=True)
class Edit:
    entity_id: UUID
    version: int
    ticket: UUID


@contextmanager
def _authorized() -> Iterator[None]:
    try:
        yield
    except PermissionDenied:
        logging.getLogger(__name__).warning(
            "Football access denied", extra={"event": "staff_access_denied"}
        )
        raise


def _lock(edit: Edit) -> Entity:
    if not isinstance(edit.ticket, UUID) or not edit.ticket.int:
        raise ValidationError("Correction reference required.")
    kind = Entity.objects.values_list("kind", flat=True).get(pk=edit.entity_id)
    if kind == Kind.EVENT:
        parent = MatchEvent.objects.values_list("fixture_id", flat=True).get(pk=edit.entity_id)
        Fixture.objects.select_for_update().get(pk=parent)
    item = TYPES[kind].objects.select_for_update().get(pk=edit.entity_id)
    if type(edit.version) is not int or item.version != edit.version:
        raise Conflict("stale_version")
    return item


def _record(item: Entity, actor: UUID, edit: Edit, action: str, changes: dict) -> Entity:
    save_change(item)
    EditorialCorrection.objects.create(
        entity=item,
        version=item.version,
        actor_id=actor,
        ticket=edit.ticket,
        action=action,
        changes=changes,
    )
    return item


def _value(value: object) -> object:
    return instant(value).isoformat() if isinstance(value, datetime) else value


@_authorized()
@transaction.atomic
def correct(
    editor: Editor,
    edit: Edit,
    *,
    name: str | None = None,
    kickoff: datetime | None = None,
    status: Status | None = None,
    minute: int | None = None,
    retracted: bool | None = None,
) -> Entity:
    actor = editor()
    item = _lock(edit)
    fields: dict = {}
    if name is not None:
        fields["name"] = name
    if kickoff is not None or status is not None:
        if not isinstance(item, Fixture):
            raise ValidationError("Expected a fixture.")
        if kickoff is not None:
            fields["kickoff"] = instant(kickoff)
        if status is not None:
            if status not in NEXT[Status(item.status)]:
                raise Conflict("invalid_fixture_transition")
            fields["status"] = status
    if minute is not None or retracted is not None:
        if not isinstance(item, MatchEvent):
            raise ValidationError("Expected a match event.")
        if minute is not None:
            if type(minute) is not int:
                raise ValidationError("Invalid minute.")
            fields["minute"] = minute
        if retracted is not None:
            if type(retracted) is not bool:
                raise ValidationError("Invalid withdrawal.")
            fields["retracted"] = retracted
    if not fields:
        raise ValidationError("Empty correction.")
    changes = {}
    for field, value in fields.items():
        before = getattr(item, field)
        if before != value or field not in item.overrides:
            changes[field] = [_value(before), _value(value)]
            setattr(item, field, value)
    if not changes:
        return item
    item.overrides = sorted(set(item.overrides) | changes.keys())
    remember(item, item.name)
    return _record(item, actor, edit, "correct", changes)


@_authorized()
@transaction.atomic
def resume_source(editor: Editor, edit: Edit, field: str) -> Entity:
    """End a specific override by accepting the latest retained source fact."""
    actor = editor()
    item = _lock(edit)
    if (
        field not in {"name", "kickoff", "status", "minute", "retracted"}
        or field not in item.overrides
    ):
        raise Conflict("no_such_override")
    source = item.observations.get(revision=item.source_revision)
    before = getattr(item, field)
    value = source.facts[field]
    if field == "kickoff":
        value = instant(datetime.fromisoformat(value))
    if field == "status" and value not in NEXT[Status(before)]:
        raise Conflict("invalid_fixture_transition")
    setattr(item, field, value)
    item.overrides.remove(field)
    remember(item, item.name)
    return _record(
        item,
        actor,
        edit,
        "resume",
        {field: [_value(before), _value(value)], "revision": source.revision},
    )


@_authorized()
@transaction.atomic
def add_alias(editor: Editor, edit: Edit, name: str) -> Entity:
    actor = editor()
    item = _lock(edit)
    if item.aliases.filter(normalized=checked_spelling(name)).exists():
        return item
    remember(item, name)
    return _record(item, actor, edit, "alias", {"spelling": name})


@_authorized()
@transaction.atomic
def transfer(
    editor: Editor, edit: Edit, *, team_id: UUID, role: Role, starts_at: datetime
) -> Entity:
    actor = editor()
    item = _lock(edit)
    if not isinstance(item, Person) or role not in Role.values:
        raise ValidationError("Invalid person or squad role.")
    team = Team.objects.get(pk=team_id)
    start = instant(starts_at)
    previous = item.stints.filter(role=role, team__side=team.side).order_by("-starts_at").first()
    if previous:
        if start < previous.starts_at:
            raise Conflict("backdated_transfer")
        if previous.team_id == team.pk:
            return item
        if start == previous.starts_at:
            raise Conflict("simultaneous_transfer")
        previous.ends_at = start
        previous.save(update_fields=["ends_at"])
    SquadMembership.objects.create(person=item, team=team, role=role, starts_at=start)
    return _record(
        item,
        actor,
        edit,
        "transfer",
        {
            "role": role,
            "starts_at": start.isoformat(),
            "from": str(previous.team_id) if previous else None,
            "to": str(team.pk),
        },
    )


@_authorized()
@transaction.atomic
def link(
    editor: Editor, edit: Edit, catalogue: CatalogueEditor, target: Target, *, linked: bool
) -> Entity:
    actor = lock_link_target(target, catalogue)
    if editor() != actor:
        raise PermissionDenied
    if type(linked) is not bool:
        raise ValidationError("Explicit link state required.")
    item = _lock(edit)
    endpoint = {target.kind + "_id": target.object_id}
    reference = ContentFootballLink.objects.filter(entity=item, **endpoint)
    if linked:
        if isinstance(item, MatchEvent) and item.retracted:
            raise Conflict("withdrawn_event")
        if reference.exists():
            return item
        ContentFootballLink.objects.create(entity=item, **endpoint)
    else:
        deleted, _ = reference.delete()
        if not deleted:
            return item
    return _record(
        item,
        actor,
        edit,
        "link" if linked else "unlink",
        {"kind": target.kind, "id": str(target.object_id), "version": target.version},
    )
