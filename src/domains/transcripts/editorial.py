"""Immutable drafts, human decisions and source-bound editorial history."""

from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from domains.content.commands import Conflict
from domains.content.models import State
from domains.content.services import Target
from domains.processing.models import ProcessingAttempt

from .authority import Authority, Context, context, current_rows, current_version
from .models import Chapter, Revision, Segment, Status, TextRequest, Track
from .validation import Document, integer, language, validate


def expect(ctx: Context, version: int) -> None:
    integer(version, 0, 2**53 - 1)
    if version != ctx.edition.version:
        raise Conflict("stale_version")


def advance(ctx: Context) -> int:
    ctx.edition.version += 1
    ctx.edition.save(update_fields=["version"])
    return ctx.edition.version


def evidence(row: Revision) -> None:
    if row.attempt_id:
        attempt = row.attempt
        if not attempt or not attempt.destination_id or not current_version(attempt.destination_id):
            raise PermissionDenied


def canonical_for(ctx: Context, track: str, tag: str, reference: UUID | None) -> Revision | None:
    language(tag)
    if track not in Track.values or (track == Track.TRANSCRIPT) != (reference is None):
        raise ValidationError("Invalid source reference.")
    if reference is None:
        return None
    row = (
        current_rows(ctx)
        .filter(pk=reference, track=Track.TRANSCRIPT, status=Status.PUBLISHED)
        .first()
    )
    if not row:
        raise Conflict("stale_transcript")
    evidence(row)
    if track == Track.TRANSLATION and tag == row.language:
        raise ValidationError("Translation language must differ.")
    return row


def insert(
    ctx: Context,
    track: str,
    tag: str,
    doc: Document,
    canonical: Revision | None,
    *,
    previous: Revision | None = None,
    attempt: ProcessingAttempt | None = None,
    cost: int | None = None,
) -> Revision:
    if canonical and track == Track.TRANSLATION:
        timings = (
            Segment.objects.filter(revision=canonical)
            .order_by("position")
            .values_list("start_ms", "end_ms")
        )
        if list(timings) != [(s["start_ms"], s["end_ms"]) for s in doc.segments]:
            raise ValidationError("Translation timing mismatch.")
    # A newer draft supersedes older pending work, never a published transcript.
    drafts = Revision.objects.filter(edition=ctx.edition, track=track, status=Status.DRAFT)
    if track != Track.TRANSCRIPT:
        drafts = drafts.filter(language=tag)
    drafts.update(status=Status.RETIRED)
    row = Revision.objects.create(
        edition=ctx.edition,
        source=ctx.source,
        episode_version=ctx.episode.version,
        tenant=ctx.tenant,
        generation=ctx.generation,
        track=track,
        language=tag,
        canonical=canonical,
        previous=previous,
        number=advance(ctx),
        duration_ms=ctx.duration,
        author=ctx.actor,
        captions=doc.captions,
        summary=doc.summary,
        attempt=attempt,
        cost_micros=cost,
    )
    Segment.objects.bulk_create(
        [Segment(revision=row, position=i, **segment) for i, segment in enumerate(doc.segments)],
        batch_size=250,
    )
    Chapter.objects.bulk_create(
        [Chapter(revision=row, position=i, **chapter) for i, chapter in enumerate(doc.chapters)]
    )
    return row


@transaction.atomic
def draft(
    editor: Authority,
    target: Target,
    source: UUID,
    *,
    expected: int,
    tag: str,
    body: dict,
    track: str = Track.TRANSCRIPT,
    canonical: UUID | None = None,
    previous: UUID | None = None,
) -> Revision:
    ctx = context(editor, target, source)
    expect(ctx, expected)
    base = canonical_for(ctx, track, tag, canonical)
    prior = None
    if previous is not None:
        prior = (
            current_rows(ctx)
            .filter(
                pk=previous,
                track=track,
                language=tag,
                canonical=base,
                status__in=(Status.DRAFT, Status.PUBLISHED),
            )
            .first()
        )
        if not prior:
            raise PermissionDenied
        evidence(prior)
    doc = validate(track, body, ctx.duration)
    return insert(ctx, track, tag, doc, base, previous=prior)


def pending(ctx: Context, revision: UUID) -> Revision:
    row = current_rows(ctx).filter(pk=revision).first()
    if not row:
        raise PermissionDenied
    if row.status != Status.DRAFT:
        raise Conflict("invalid_transition")
    evidence(row)
    canonical_for(ctx, row.track, row.language, row.canonical_id)
    return row


@transaction.atomic
def review(editor: Authority, target: Target, source: UUID, revision: UUID) -> dict:
    """Human-only draft inspection under fresh publishing authority."""
    ctx = context(editor, target, source, publish=True)
    row = pending(ctx, revision)
    provenance = None
    if row.attempt:
        request = TextRequest.objects.get(job_id=row.attempt.job_id)
        provenance = {
            "provider": request.provider,
            "model": request.model,
            "prompt": request.prompt,
            "build": request.build,
            "cost_micros": row.cost_micros,
            "generated_at": row.attempt.completed_at,
        }
    return {
        "version": ctx.edition.version,
        "revision": row.pk,
        "language": row.language,
        "track": row.track,
        "canonical": row.canonical_id,
        "previous": row.previous_id,
        "captions": row.captions,
        "summary": row.summary,
        "provenance": provenance,
        "segments": list(
            Segment.objects.filter(revision=row)
            .order_by("position")
            .values("start_ms", "end_ms", "text", "speaker")
        ),
        "chapters": list(
            Chapter.objects.filter(revision=row)
            .order_by("position")
            .values("start_ms", "end_ms", "title", "description")
        ),
    }


@transaction.atomic
def decide(
    editor: Authority, target: Target, source: UUID, revision: UUID, *, expected: int, approve: bool
) -> int:
    ctx = context(editor, target, source, publish=True)
    expect(ctx, expected)
    row = pending(ctx, revision)
    if ctx.actor == row.author:
        raise PermissionDenied
    if type(approve) is not bool:
        raise ValidationError("Explicit editorial decision required.")
    if approve:
        if ctx.episode.status != State.PUBLISHED or ctx.episode.show.status != State.PUBLISHED:
            raise Conflict("invalid_transition")
        live = Revision.objects.filter(edition=ctx.edition, status=Status.PUBLISHED)
        if row.track == Track.TRANSCRIPT:
            live.filter(track=Track.TRANSCRIPT).update(status=Status.RETIRED)
            Revision.objects.filter(
                edition=ctx.edition,
                canonical__isnull=False,
                status__in=(Status.DRAFT, Status.PUBLISHED),
            ).update(status=Status.STALE)
        else:
            live.filter(track=row.track, language=row.language).update(status=Status.RETIRED)
    row.reviewer = ctx.actor
    row.reviewed_at = timezone.now()
    row.status = Status.PUBLISHED if approve else Status.RETIRED
    row.save(update_fields=["reviewer", "reviewed_at", "status"])
    return advance(ctx)


@transaction.atomic
def withdraw(
    editor: Authority, target: Target, source: UUID, revision: UUID, *, expected: int
) -> int:
    ctx = context(editor, target, source, publish=True)
    expect(ctx, expected)
    rows = current_rows(ctx)
    if not rows.filter(pk=revision, status=Status.PUBLISHED).exists():
        raise PermissionDenied
    rows.filter(
        Q(pk=revision) | Q(canonical_id=revision), status__in=(Status.PUBLISHED, Status.DRAFT)
    ).update(status=Status.STALE)
    return advance(ctx)
