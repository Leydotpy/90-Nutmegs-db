"""Serialize transitions on the workflow row, then lock the immutable input revision."""

from datetime import timedelta
from random import SystemRandom
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from domains.media.intents import PLATFORM
from domains.media.models import AssetVersion
from domains.media.models import State as MediaState
from domains.media.services import retire
from integrations.registry import MAX_ATTEMPTS

from .messages import append
from .models import ACTIVE, TERMINAL, ProcessingAttempt, ProcessingJob, State, Workflow

jitter = SystemRandom()


def locked(workflow_id: UUID) -> Workflow:
    flow = Workflow.objects.select_for_update().get(pk=workflow_id, tenant_id=PLATFORM)
    flow.source = (
        AssetVersion.objects.select_for_update(of=("self",))
        .select_related("asset", "location", "intent")
        .get(pk=flow.source_id, asset__tenant_id=PLATFORM)
    )
    return flow


DISPOSABLE = (MediaState.PENDING, MediaState.UNKNOWN, MediaState.ISSUED, MediaState.READY)


def _discard(lease: ProcessingAttempt) -> None:
    # Only a server-reserved private revision is ever a removal candidate.
    if lease.destination_id is None:
        return
    # Finalisation can hold the child while waiting for the parent. Do not invert that lock.
    output = (
        AssetVersion.objects.select_for_update(skip_locked=True)
        .filter(pk=lease.destination_id, state__in=DISPOSABLE)
        .first()
    )
    if output is not None:
        retire(output, MediaState.WITHDRAWN, "processing_abandoned")


@transaction.atomic
def retire_abandoned() -> None:
    """Catch allocations that were still issuing or locked at the cancellation boundary."""
    abandoned = ProcessingAttempt.objects.filter(
        Q(state__in=(State.FAILED, State.EXPIRED, State.CANCELLED))
        | Q(job__workflow__withdrawn_at__isnull=False),
        job__workflow__tenant_id=PLATFORM,
    )
    rows = (
        AssetVersion.objects.select_for_update(skip_locked=True)
        .filter(pk__in=abandoned.values("destination_id"), state__in=DISPOSABLE)
        .order_by("pk")[:10]
    )
    for output in rows:
        retire(output, MediaState.WITHDRAWN, "processing_abandoned")


def finish(
    flow: Workflow,
    job: ProcessingJob,
    lease: ProcessingAttempt,
    state: State,
    reason: str = "",
    *,
    retryable: bool = False,
) -> None:
    now = timezone.now()
    if state != State.SUCCEEDED:
        _discard(lease)
    lease.finished_at = now
    lease.state = state
    lease.reason = reason
    lease.save()
    job.reason = reason
    job.state = state
    if (
        retryable
        and not flow.cancelled_at
        and not flow.withdrawn_at
        and lease.number < MAX_ATTEMPTS
    ):
        delay = timedelta(seconds=jitter.uniform(1, 2**lease.number))
        if now + delay < flow.deadline:
            job.state = State.QUEUED
            job.available_at = now + delay
    job.save()
    flow.check_at = now
    flow.save(update_fields=["check_at"])


def stop(flow: Workflow, *, withdrawn: bool) -> None:
    """A user cancellation races completion. A withdrawn input fences all results immediately."""
    now = timezone.now()
    if withdrawn:
        flow.withdrawn_at = now
    for job in flow.jobs.order_by("position"):
        if job.state in TERMINAL:
            if withdrawn and job.state == State.SUCCEEDED:
                _discard(job.attempts.get(state=State.SUCCEEDED))
            continue
        if job.state == State.QUEUED:
            job.state = State.CANCELLED
            job.reason = "WITHDRAWN" if withdrawn else "CANCELLED"
            job.save()
            continue
        lease = job.attempts.get(state__in=ACTIVE)
        if not lease.cancel_id and now < lease.expires_at:
            append(flow, job, lease, cancel=True)
        if withdrawn or now >= lease.expires_at:
            finish(flow, job, lease, State.CANCELLED, "WITHDRAWN" if withdrawn else "CANCELLED")
        else:
            lease.state = job.state = State.CANCEL_REQUESTED
            lease.save()
            job.save()
    flow.check_at = None if withdrawn else now
    flow.save(update_fields=["withdrawn_at", "check_at"])


def withdrawn(flow: Workflow) -> bool:
    if flow.withdrawn_at:
        return True
    if flow.source.state != MediaState.READY:
        stop(flow, withdrawn=True)
        return True
    return False
