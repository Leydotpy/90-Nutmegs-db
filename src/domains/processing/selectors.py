"""Bounded operational views. No provider identifiers, credentials or raw payloads."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Min, Prefetch, Q

from domains.content.commands import Editor
from domains.content.services import Target, lock_retirement
from domains.media.intents import PLATFORM, scope
from domains.media.models import MediaAsset
from domains.media.models import State as MediaState
from nutmegs.contracts.v1 import services_pb2 as w

from .commands import scoped
from .models import ACTIVE, TERMINAL, ProcessingAttempt, ProcessingJob, State, Workflow


@dataclass(frozen=True)
class Attempt:
    id: UUID
    number: int
    state: str
    reason: str
    submitted: UUID
    submitted_at: datetime
    expires_at: datetime
    result: UUID | None
    build: UUID | None
    output: UUID | None


@dataclass(frozen=True)
class Progress:
    operation: str
    state: str
    reason: str
    optional: bool
    history: tuple[Attempt, ...]


@dataclass(frozen=True)
class Report:
    workflow: UUID
    source: UUID
    deadline: datetime
    state: str
    completed: int
    steps: tuple[Progress, ...]


def _history(row: ProcessingAttempt, removed: bool) -> Attempt:
    available = (
        not removed
        and row.state == State.SUCCEEDED
        and row.destination is not None
        and row.destination.state == MediaState.READY
    )
    return Attempt(
        row.id,
        row.number,
        row.state,
        row.reason,
        row.submitted_id,
        row.submitted_at,
        row.expires_at,
        row.result_id,
        row.build_id,
        row.destination_id if available else None,
    )


@transaction.atomic
def report(editor: Editor, target: Target, workflow_id: UUID) -> Report:
    lock_retirement(target, editor)
    flow = scoped(target, workflow_id)
    removed = flow.source.state != MediaState.READY or flow.withdrawn_at is not None
    attempts = ProcessingAttempt.objects.select_related("destination").order_by("number")
    jobs = flow.jobs.order_by("position").prefetch_related(Prefetch("attempts", queryset=attempts))
    steps = tuple(
        Progress(
            w.Operation.Name(job.operation),
            job.state,
            job.reason,
            job.optional,
            tuple(_history(row, removed) for row in job.attempts.all()),
        )
        for job in jobs
    )
    completed = sum(step.state in TERMINAL for step in steps)
    if removed:
        state = "WITHDRAWN"
    elif completed != len(steps):
        state = "CANCELLING" if flow.cancelled_at else "PENDING"
    elif all(step.state == State.SUCCEEDED for step in steps):
        state = "SUCCEEDED"
    elif flow.cancelled_at:
        state = "CANCELLED"
    elif all(step.optional or step.state == State.SUCCEEDED for step in steps):
        state = "PARTIAL"
    else:
        state = "FAILED"
    return Report(flow.id, flow.source_id, flow.deadline, state, completed, steps)


@transaction.atomic
def recent(
    editor: Editor, target: Target, *, before: tuple[datetime, UUID] | None = None, limit: int = 10
) -> list[tuple[datetime, UUID]]:
    if not 1 <= limit <= 25:
        raise ValueError("Invalid processing page size")
    lock_retirement(target, editor)
    rows = Workflow.objects.filter(
        tenant_id=PLATFORM, source__asset__in=MediaAsset.objects.filter(**scope(target))
    )
    if before:
        at, key = before
        rows = rows.filter(Q(created_at__lt=at) | Q(created_at=at, pk__lt=key))
    return list(rows.order_by("-created_at", "-pk").values_list("created_at", "pk")[:limit])


def pressure() -> dict:
    """Internal monitoring only. Keep label cardinality independent of the number of jobs."""
    return ProcessingJob.objects.filter(workflow__tenant_id=PLATFORM).aggregate(
        active=Count("pk", filter=Q(state__in=ACTIVE)),
        queued=Count("pk", filter=Q(state=State.QUEUED)),
        oldest=Min("workflow__created_at", filter=Q(state=State.QUEUED)),
        saturated=Count("pk", filter=Q(state=State.QUEUED, reason="OVER_CAPACITY")),
        exhausted=Count("pk", filter=Q(state__in=(State.FAILED, State.EXPIRED))),
    )
