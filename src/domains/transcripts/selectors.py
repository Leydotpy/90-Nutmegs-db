"""Recheck text-specific access for every page and caption export."""

import hashlib
from collections.abc import Mapping
from html import escape
from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from domains.commerce.authority import current_scope
from domains.commerce.models import Action
from domains.commerce.policy import AccessPolicy, Listener, Resource
from domains.content.commands import Conflict
from domains.content.selectors import released_episode

from .authority import master
from .editorial import evidence
from .models import Chapter, Revision, Segment, Status, Track
from .validation import language, plain

SALT = "transcripts.private.v1"


def _published(viewer: Listener, episode: UUID, track: str, tag: str) -> Revision:
    if not isinstance(viewer, Listener):
        raise PermissionDenied
    language(tag)
    if track not in Track.values:
        raise ValidationError("Unknown track.")
    item = released_episode(episode, timezone.now())
    if not item:
        raise PermissionDenied
    tenant, generation = current_scope(item.show)
    resource = Resource(tenant, item.show_id, episode)
    decision = AccessPolicy.evaluate(viewer, resource, Action.TRANSCRIPT)
    if (
        not decision.allowed
        or decision.revision != item.version
        or decision.generation != generation
    ):
        raise PermissionDenied
    row = (
        Revision.objects.filter(
            edition__episode=item,
            status=Status.PUBLISHED,
            tenant=tenant,
            generation=generation,
            track=track,
            language=tag,
            episode_version=item.version,
        )
        .select_related("canonical", "attempt", "canonical__attempt")
        .first()
    )
    if not row:
        raise PermissionDenied
    try:
        master(item, tenant, row.source_id)
    except Conflict:
        raise PermissionDenied from None
    # A competing approval or withdrawal may have committed while we waited for the master.
    if not Revision.objects.filter(pk=row.pk, status=Status.PUBLISHED).exists():
        raise PermissionDenied
    evidence(row)
    if row.canonical:
        if row.canonical.status != Status.PUBLISHED:
            raise PermissionDenied
        evidence(row.canonical)
    if decision.expires_at is None or decision.expires_at <= timezone.now():
        raise PermissionDenied
    return row


@transaction.atomic
def page(
    viewer: Listener,
    episode: UUID,
    track: str,
    tag: str,
    *,
    chapters: bool = False,
    cursor: str | None = None,
    size: int = 25,
    query: str = "",
) -> dict:
    if type(size) is not int or not 1 <= size <= 100:
        raise ValidationError("invalid_page_size")
    if track == Track.SUMMARY or type(chapters) is not bool:
        raise ValidationError("Expected timed text.")
    query = plain(query, 80, optional=True)
    if query and chapters:
        raise ValidationError("Only segment search is supported.")
    row = _published(viewer, episode, track, tag)
    scope = hashlib.sha256(
        f"{viewer.subject}/{episode}/{track}/{tag}/{chapters}/{query}".encode()
    ).hexdigest()
    position = -1
    if cursor is not None:
        try:
            if not isinstance(cursor, str) or len(cursor) > 512:
                raise ValueError
            owner, revision, position = signing.loads(cursor, salt=SALT, max_age=900)
            if owner != scope:
                raise ValueError
            if revision != str(row.pk):
                raise Conflict("collection_changed")
        except ValueError, TypeError, signing.BadSignature:
            raise ValidationError("invalid_cursor") from None
    data: list[Mapping[str, object]]
    if chapters:
        data = list(
            Chapter.objects.filter(revision=row, position__gt=position)
            .order_by("position")
            .values("position", "start_ms", "end_ms", "title", "description")[: size + 1]
        )
    else:
        cues = Segment.objects.filter(revision=row, position__gt=position)
        if query:
            cues = cues.filter(text__icontains=query)
        data = list(
            cues.order_by("position").values("position", "start_ms", "end_ms", "text", "speaker")[
                : size + 1
            ]
        )
    next_cursor = None
    if len(data) > size:
        next_cursor = signing.dumps([scope, str(row.pk), data[size - 1]["position"]], salt=SALT)
    return {
        "revision": row.pk,
        "canonical": row.canonical_id,
        "language": row.language,
        "track": row.track,
        "captions": row.captions,
        "duration_ms": row.duration_ms,
        "results": data[:size],
        "next_cursor": next_cursor,
    }


@transaction.atomic
def summary(viewer: Listener, episode: UUID, tag: str) -> dict:
    row = _published(viewer, episode, Track.SUMMARY, tag)
    return {
        "revision": row.pk,
        "canonical": row.canonical_id,
        "language": row.language,
        "summary": row.summary,
    }


def _time(milliseconds: int, separator: str) -> str:
    seconds, ms = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{ms:03}"


@transaction.atomic
def captions(viewer: Listener, episode: UUID, track: str, tag: str, extension: str) -> str:
    if extension not in ("vtt", "srt") or track == Track.SUMMARY:
        raise ValidationError("Unknown caption format.")
    row = _published(viewer, episode, track, tag)
    if not row.captions:
        raise PermissionDenied
    vtt = extension == "vtt"
    separator = "." if vtt else ","
    lines = ["WEBVTT", ""] if vtt else []
    for cue in Segment.objects.filter(revision=row).order_by("position"):
        start = _time(cue.start_ms, separator)
        end = _time(cue.end_ms, separator)
        words = escape(cue.text, quote=False)
        if cue.speaker:
            speaker = escape(cue.speaker, quote=False)
            words = f"<v {speaker}>{words}</v>" if vtt else f"{speaker}: {words}"
        lines.extend([str(cue.position + 1), f"{start} --> {end}", words, ""])
    return "\n".join(lines) + "\n"
