"""Commands use the live catalogue + media editor. A tenant never comes from the caller."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from domains.content.commands import Editor
from domains.content.services import Target, lock_link_target, lock_retirement
from domains.media.intents import PLATFORM, reserve, scope
from domains.media.models import Access, AssetVersion, MediaAsset, Role, UploadIntent
from domains.media.models import State as MediaState
from domains.media.ports import Storage, Upload
from integrations.validation import MAX_JOB_TIME
from nutmegs.contracts.v1 import services_pb2 as w

from .limits import admit
from .models import ACTIVE, TERMINAL, ProcessingJob, Workflow
from .profiles import PROFILES, TEXT_OPERATIONS


class Conflict(Exception):
    """The retry, source revision or attempt is no longer valid."""


@dataclass(frozen=True)
class Step:
    operation: w.Operation
    after: tuple[int, ...] = ()
    optional: bool = False


def _validate(steps: tuple[Step, ...], source: AssetVersion) -> None:
    if not 1 <= len(steps) <= len(PROFILES) or all(step.optional for step in steps):
        raise ValidationError("Invalid processing plan.")
    for index, step in enumerate(steps):
        if (
            type(step.operation) is not int
            or step.operation not in PROFILES
            or PROFILES[step.operation].source != source.asset.kind
            or type(step.optional) is not bool
            or any(type(i) is not int or not 0 <= i < index for i in step.after)
            or len(set(step.after)) != len(step.after)
            or any(steps[i].optional and not step.optional for i in step.after)
        ):
            raise ValidationError("Unsupported processing step or dependency.")
    if len({step.operation for step in steps}) != len(steps):
        raise ValidationError("Repeated processing operation.")


@transaction.atomic
def plan(
    editor: Editor,
    target: Target,
    source_id: UUID,
    steps: tuple[Step, ...],
    *,
    key: UUID,
    budget: timedelta = timedelta(hours=1),
    text_request: UUID | None = None,
) -> Workflow:
    actor = lock_link_target(target, editor)
    if not isinstance(key, UUID) or not key.int or not timedelta(0) < budget <= MAX_JOB_TIME:
        raise ValidationError("Invalid processing request.")
    source = (
        AssetVersion.objects.select_for_update(of=("self",))
        .select_related("asset")
        .filter(
            pk=source_id,
            state=MediaState.READY,
            asset__in=MediaAsset.objects.filter(source=None, **scope(target)),
            registration__variant__role=Role.MASTER,
        )
        .first()
    )
    if source is None:
        raise PermissionDenied
    _validate(steps, source)
    payload = [asdict(target), source_id, [asdict(step) for step in steps], budget]
    # Only an admitted, episode-scoped text command may select a specialist profile.
    text_steps = [s for s in steps if s.operation in TEXT_OPERATIONS]
    if text_steps or text_request is not None:
        if (
            target.kind != "episode"
            or len(text_steps) != 1
            or not isinstance(text_request, UUID)
            or not text_request.int
        ):
            raise ValidationError("Missing text job context.")
        payload.append(text_request)
    fingerprint = hashlib.sha256(
        json.dumps(payload, default=str, sort_keys=True).encode()
    ).hexdigest()
    prior = Workflow.objects.filter(tenant_id=PLATFORM, actor_id=actor, retry_key=key).first()
    if prior:
        if prior.fingerprint != fingerprint:
            raise Conflict("retry_conflict")
        return prior
    admit(len(steps))
    now = timezone.now()
    flow = Workflow.objects.create(
        tenant_id=PLATFORM,
        source=source,
        target_version=target.version,
        actor_id=actor,
        retry_key=key,
        fingerprint=fingerprint,
        created_at=now,
        check_at=now,
        deadline=now + budget,
    )
    jobs: list[ProcessingJob] = []
    for position, step in enumerate(steps):
        job = ProcessingJob.objects.create(
            workflow=flow, position=position, operation=step.operation, optional=step.optional
        )
        if step.after:
            job.requires.add(*(jobs[i] for i in step.after))
        jobs.append(job)
    return flow


def scoped(target: Target, workflow_id: UUID) -> Workflow:
    flow = (
        Workflow.objects.select_for_update(of=("self",))
        .filter(
            pk=workflow_id,
            tenant_id=PLATFORM,
            source__asset__in=MediaAsset.objects.filter(**scope(target)),
        )
        .first()
    )
    if flow is None:
        raise PermissionDenied
    return flow


@transaction.atomic
def reserve_output(
    editor: Editor,
    target: Target,
    workflow_id: UUID,
    attempt_id: UUID,
    *,
    content_type: str,
    size: int,
    sha256: str,
    store: Storage,
) -> UploadIntent:
    """Trusted staging after encoding. The worker never chooses a destination or parent."""
    actor = lock_link_target(target, editor)
    flow = scoped(target, workflow_id)
    if flow.actor_id != actor or flow.target_version != target.version:
        raise PermissionDenied
    job = flow.jobs.filter(attempts__pk=attempt_id).first()
    if not job:
        raise PermissionDenied
    lease = job.attempts.get(pk=attempt_id)
    if (
        lease.state not in ACTIVE
        or flow.cancelled_at
        or flow.withdrawn_at
        or lease.expires_at <= timezone.now()
        or not AssetVersion.objects.select_for_update()
        .filter(pk=flow.source_id, state=MediaState.READY)
        .exists()
    ):
        raise Conflict("inactive_attempt")
    profile = PROFILES[job.operation]
    spec = Upload(
        profile.output, profile.role, Access.PRIVATE, content_type, size, sha256, flow.source_id
    )
    key = lease.destination.intent.retry_key if lease.destination else uuid4()
    intent = reserve(editor, target, spec, key=key, store=store)
    if not lease.destination_id:
        lease.destination = intent.version
        lease.save(update_fields=["destination"])
    return intent


@transaction.atomic
def cancel(editor: Editor, target: Target, workflow_id: UUID) -> None:
    from .transitions import stop

    actor = lock_retirement(target, editor)
    flow = scoped(target, workflow_id)
    if flow.cancelled_at or not flow.jobs.exclude(state__in=TERMINAL).exists():
        return
    flow.cancelled_at = timezone.now()
    flow.cancelled_by = actor
    flow.save(update_fields=["cancelled_at", "cancelled_by"])
    stop(flow, withdrawn=False)
