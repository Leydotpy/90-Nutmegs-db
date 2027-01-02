"""DJ-10 owns delivery and evidence. Only a verified artifact can become a draft."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from domains.content.commands import Conflict, Editor
from domains.content.services import Target
from domains.media.models import Access, AssetVersion, Role
from domains.processing.commands import Step, plan
from domains.processing.models import ProcessingAttempt, State
from nutmegs.contracts.v1 import services_pb2 as w

from .authority import context, current_rows, current_version
from .editorial import canonical_for, expect, insert
from .models import Revision, Status, TextRequest, Track
from .validation import decode, integer, validate

OPERATIONS = {
    Track.TRANSCRIPT: w.SPEECH_TRANSCRIBE,
    Track.TRANSLATION: w.AI_TRANSLATE,
    Track.SUMMARY: w.AI_SUMMARISE,
}


@dataclass(frozen=True)
class Policy:
    provider: str
    model: str
    prompt: str
    build: UUID
    max_cost_micros: int


# Local server-side allowlist for this source, purpose and language. No default provider.
type Authorize = Callable[[AssetVersion, str, str], Policy | None]


def check_policy(policy: Policy | None) -> Policy:
    if (
        not isinstance(policy, Policy)
        or not isinstance(policy.build, UUID)
        or not policy.build.int
        or any(
            not isinstance(value, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value)
            for value in (policy.provider, policy.model, policy.prompt)
        )
    ):
        raise PermissionDenied
    integer(policy.max_cost_micros, 0, 10**12)
    return policy


@transaction.atomic
def submit(
    editor: Editor,
    target: Target,
    source: UUID,
    *,
    expected: int,
    track: str,
    tag: str,
    key: UUID,
    authorize: Authorize,
    canonical: UUID | None = None,
    optional: bool = False,
) -> TextRequest:
    ctx = context(editor, target, source)
    if ctx.tenant is not None:
        raise PermissionDenied
    if not isinstance(key, UUID) or not key.int or type(optional) is not bool:
        raise ValidationError("Invalid job options.")
    base = canonical_for(ctx, track, tag, canonical)
    policy = check_policy(authorize(ctx.source, track, tag))
    prior = (
        TextRequest.objects.select_related("job")
        .filter(job__workflow__actor_id=ctx.actor, job__workflow__retry_key=key)
        .first()
    )
    if prior:
        if (
            prior.source_id != source
            or prior.episode_version != target.version
            or prior.edition_id != ctx.edition.pk
            or prior.expected != expected
            or prior.track != track
            or prior.language != tag
            or prior.canonical_id != canonical
            or prior.job.optional != optional
        ):
            raise Conflict("idempotency_conflict")
        return prior
    expect(ctx, expected)
    request_id = uuid4()
    operation = OPERATIONS[Track(track)]
    steps = (
        (Step(w.AUDIO_NORMALISE), Step(operation, (0,), True)) if optional else (Step(operation),)
    )
    workflow = plan(editor, target, source, steps, key=key, text_request=request_id)
    if workflow.actor_id != ctx.actor:
        raise PermissionDenied
    return TextRequest.objects.create(
        pk=request_id,
        edition=ctx.edition,
        source=ctx.source,
        episode_version=target.version,
        track=track,
        language=tag,
        canonical=base,
        expected=expected,
        job=workflow.jobs.get(operation=operation),
        provider=policy.provider,
        model=policy.model,
        prompt=policy.prompt,
        build=policy.build,
        max_cost_micros=policy.max_cost_micros,
    )


def _document(request: TextRequest, attempt: ProcessingAttempt, raw: bytes) -> tuple[dict, int]:
    output = attempt.destination
    if not output or not current_version(output.pk):
        raise PermissionDenied
    record = output.registration
    if (
        output.asset.source_id != request.source_id
        or output.asset.access != Access.PRIVATE
        or record.variant.role != Role.TRANSCRIPT
        or record.detected_type != "application/json"
        or not isinstance(raw, bytes)
        or len(raw) != record.size
        or hashlib.sha256(raw).hexdigest() != record.sha256
    ):
        raise ValidationError("Artifact mismatch.")
    body = decode(raw)
    cost = body.pop("cost_micros", None)
    content = body.pop("content", None)
    if not isinstance(cost, int) or not isinstance(content, dict):
        raise ValidationError("Incomplete result.")
    integer(cost, 0, request.max_cost_micros)
    expected = {
        "schema": "timed-text.v1",
        "source": str(request.source_id),
        "job": str(request.job_id),
        "language": request.language,
        "track": request.track,
        "canonical": str(request.canonical_id) if request.canonical_id else None,
        "provider": request.provider,
        "model": request.model,
        "prompt": request.prompt,
    }
    if body != expected:
        raise ValidationError("Invalid provenance.")
    return content, cost


@transaction.atomic
def apply(
    editor: Editor,
    target: Target,
    request_id: UUID,
    attempt_id: UUID,
    raw: bytes,
    *,
    authorize: Authorize,
) -> Revision:
    """Pass the exact bounded bytes read privately outside the transaction."""
    request = TextRequest.objects.select_related("job__workflow").filter(pk=request_id).first()
    if not request:
        raise PermissionDenied
    ctx = context(editor, target, request.source_id)
    job = request.job
    flow = job.workflow
    if (
        ctx.actor != flow.actor_id
        or ctx.edition.pk != request.edition_id
        or target.version != request.episode_version
        or ctx.tenant is not None
        or flow.source_id != request.source_id
        or flow.target_version != target.version
        or flow.withdrawn_at
        or flow.cancelled_at
        or job.operation != OPERATIONS[Track(request.track)]
    ):
        raise PermissionDenied
    policy = check_policy(authorize(ctx.source, request.track, request.language))
    if policy != Policy(
        request.provider, request.model, request.prompt, request.build, request.max_cost_micros
    ):
        raise PermissionDenied
    request = TextRequest.objects.select_for_update().get(pk=request.pk)
    if request.invalidated_at or job.state != State.SUCCEEDED:
        raise Conflict("inactive_result")
    attempt = (
        job.attempts.select_related("destination__asset", "destination__registration__variant")
        .filter(
            pk=attempt_id,
            state=State.SUCCEEDED,
            result_id__isnull=False,
            completed_at__isnull=False,
            build_id=request.build,
        )
        .first()
    )
    if not attempt:
        raise PermissionDenied
    body, cost = _document(request, attempt, raw)
    prior = current_rows(ctx).filter(attempt=attempt).first()
    if prior:
        if prior.status not in (Status.DRAFT, Status.PUBLISHED):
            raise Conflict("inactive_result")
        return prior
    expect(ctx, request.expected)
    base = canonical_for(ctx, request.track, request.language, request.canonical_id)
    doc = validate(request.track, body, ctx.duration)
    return insert(ctx, request.track, request.language, doc, base, attempt=attempt, cost=cost)
