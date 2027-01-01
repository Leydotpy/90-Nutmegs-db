"""Bounded maintenance for queued jobs, worker snapshots, lease expiry and source removal."""

from uuid import UUID

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from domains.content.commands import Editor
from domains.content.services import Target, lock_link_target
from domains.events.models import EventRecord
from domains.events.records import OUTBOX, outside_transaction
from domains.media.intents import PLATFORM
from domains.media.models import State as MediaState
from integrations.control import ControlTransport
from integrations.validation import ContractError
from nutmegs.contracts.v1 import services_pb2 as w

from .commands import scoped
from .limits import ATTEMPT_TIME, POLL, capacity
from .messages import append, inspect
from .models import ACTIVE, TERMINAL, ProcessingAttempt, ProcessingJob, State, Workflow
from .transitions import finish, locked, retire_abandoned, withdrawn


def _dispatched(lease: ProcessingAttempt) -> bool:
    return EventRecord.objects.filter(
        mailbox=OUTBOX, event_id=lease.submitted_id, state="done"
    ).exists()


def _ready(flow: Workflow, job: ProcessingJob) -> bool:
    if timezone.now() >= flow.deadline:
        job.state = State.EXPIRED
        job.reason = "DEADLINE_EXCEEDED"
        job.save()
        return False
    waiting = job.requires.exclude(state=State.SUCCEEDED)
    if waiting.filter(state__in=TERMINAL).exists():
        job.state = State.FAILED
        job.reason = "DEPENDENCY_FAILED"
        job.save()
        return False
    return not waiting.exists() and job.available_at <= timezone.now()


def _submit(flow: Workflow, job: ProcessingJob) -> None:
    if not capacity(job.optional):
        job.reason = "OVER_CAPACITY"
        job.available_at = timezone.now() + POLL
        job.save()
        return
    now = timezone.now()
    if now >= flow.deadline:
        return
    lease = ProcessingAttempt.objects.create(
        job=job,
        number=job.attempts.count() + 1,
        submitted_at=now,
        expires_at=min(now + ATTEMPT_TIME, flow.deadline),
    )
    append(flow, job, lease)
    job.state = State.DISPATCHED
    job.reason = ""
    job.save()


def _expire(flow: Workflow, job: ProcessingJob, lease: ProcessingAttempt) -> bool:
    if timezone.now() < lease.expires_at:
        return False
    if flow.cancelled_at:
        finish(flow, job, lease, State.CANCELLED, "CANCEL_TIMEOUT")
    else:
        # A dead or unresolved submit is a stream gap. Never enqueue behind it.
        delivered = _dispatched(lease)
        reason = "DEADLINE_EXCEEDED" if delivered else "OUTBOX_UNRESOLVED"
        finish(flow, job, lease, State.EXPIRED, reason, retryable=delivered)
    return True


def _advance(workflow_id: UUID, job_id: UUID, port: ControlTransport) -> None:
    with transaction.atomic():
        flow = locked(workflow_id)
        if withdrawn(flow):
            return
        job = flow.jobs.get(pk=job_id)
        if job.state in TERMINAL:
            return
        lease = job.attempts.filter(state__in=ACTIVE).first()
        if lease:
            if _expire(flow, job, lease) or not _dispatched(lease):
                return
        elif not _ready(flow, job):
            return

    # No network under a row lock. Never use a snapshot to accept an output.
    try:
        snapshot = inspect(port, job, lease)
        failure = ""
    except ContractError as exc:
        snapshot = ""
        failure = w.Failure.Name(exc.code)

    with transaction.atomic():
        flow = locked(workflow_id)
        if withdrawn(flow):
            return
        job = flow.jobs.get(pk=job_id)
        if lease is None:
            if job.state != State.QUEUED or flow.cancelled_at or not _ready(flow, job):
                return
            if failure:
                job.reason = failure
                job.available_at = timezone.now() + POLL
                job.save()
            else:
                _submit(flow, job)
            return
        current = job.attempts.filter(pk=lease.pk, state__in=ACTIVE).first()
        if current is None or _expire(flow, job, current):
            return
        job.reason = failure
        if snapshot in TERMINAL:
            job.reason = "AWAITING_RESULT"
        if (job.state == State.DISPATCHED and snapshot == State.ACCEPTED) or (
            job.state in (State.DISPATCHED, State.ACCEPTED) and snapshot == State.RUNNING
        ):
            current.state = job.state = snapshot
            current.save(update_fields=["state"])
        job.save(update_fields=["state", "reason"])


def reconcile(workflow_id: UUID, port: ControlTransport) -> None:
    """Scheduler-only. Recheck every decision under lock even after a concurrent operator retry."""
    outside_transaction()
    with transaction.atomic():
        flow = locked(workflow_id)
        if withdrawn(flow):
            return
        jobs = list(
            flow.jobs.exclude(state__in=TERMINAL).order_by("position").values_list("pk", flat=True)
        )
        flow.check_at = timezone.now() + POLL if jobs else None
        flow.save(update_fields=["check_at"])
    for job_id in jobs:
        _advance(workflow_id, job_id, port)


def sweep(port: ControlTransport, limit: int = 5) -> int:
    outside_transaction()
    if not 1 <= limit <= 10:
        raise ValueError("Invalid processing batch size")
    retire_abandoned()
    due = Workflow.objects.filter(
        Q(check_at__lte=timezone.now()) | ~Q(source__state=MediaState.READY),
        tenant_id=PLATFORM,
        withdrawn_at=None,
    ).order_by(F("check_at").asc(nulls_first=True), "pk")
    keys = list(due.values_list("pk", flat=True)[:limit])
    for key in keys:
        reconcile(key, port)
    return len(keys)


@transaction.atomic
def recover(editor: Editor, target: Target, workflow_id: UUID) -> None:
    """Request a fresh scheduler pass without resetting deadlines, attempts or backoff."""
    lock_link_target(target, editor)
    flow = scoped(target, workflow_id)
    if not flow.withdrawn_at:
        flow.check_at = timezone.now()
        flow.save(update_fields=["check_at"])
