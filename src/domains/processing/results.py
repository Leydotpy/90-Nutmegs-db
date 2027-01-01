"""Authenticated DJ-05 subscriber. The handler performs database work only."""

from uuid import UUID

from django.utils import timezone

from domains.events.inbox import consume_one
from domains.events.models import EventRecord
from domains.events.records import OUTBOX, quarantined
from domains.media.intents import PLATFORM, ticket
from domains.media.models import Access, AssetVersion
from domains.media.models import State as MediaState
from integrations.event_routes import EventRoute
from integrations.ports import EventConsumer
from integrations.registry import capability_owner
from integrations.validation import ContractError, instant, match_result, require
from nutmegs.contracts.v1 import services_pb2 as w

from .messages import identity
from .models import ACTIVE, ProcessingAttempt, ProcessingJob, State, Workflow
from .profiles import PROFILES
from .transitions import finish, locked, withdrawn

ACTIVE_STATES: dict[str, w.JobState] = {
    State.DISPATCHED: w.DISPATCHED,
    State.ACCEPTED: w.ACCEPTED,
    State.RUNNING: w.RUNNING,
    State.CANCEL_REQUESTED: w.CANCEL_REQUESTED,
}
SUBSCRIPTION = "processing-results"
SERVICES = frozenset(capability_owner(operation) for operation in PROFILES)


def _output(
    flow: Workflow, job: ProcessingJob, lease: ProcessingAttempt, result: w.JobResult
) -> None:
    require(len(result.outputs) == 1, w.CONFLICT)
    output = result.outputs[0]
    profile = PROFILES[job.operation]
    require(output.kind == profile.artifact, w.CONFLICT)
    # DJ-09 has inspected the bytes independently, outside the inbox transaction.
    # Lock the server-assigned revision, never an arbitrary object named in a callback.
    if not lease.destination_id:
        raise ContractError(w.UNKNOWN_REFERENCE)
    version = (
        AssetVersion.objects.select_for_update(of=("self",), skip_locked=True)
        .select_related("asset", "location", "intent", "registration__variant")
        .filter(pk=lease.destination_id)
        .first()
    )
    if version is None:
        raise ContractError(w.UNAVAILABLE)
    asset = version.asset
    require(
        asset.tenant_id == flow.tenant_id
        and asset.show_id == flow.source.asset.show_id
        and asset.episode_id == flow.source.asset.episode_id
        and asset.source_id == flow.source_id
        and asset.access == Access.PRIVATE
        and asset.kind == profile.output
        and version.intent.actor_id == flow.actor_id
        and version.intent.target_version == flow.target_version
        and version.intent.role == profile.role
        and output.object == ticket(version).ref.message(),
        w.DENIED,
    )
    if version.state != MediaState.READY:
        if version.state in (MediaState.ISSUED, MediaState.ISSUING, MediaState.UNKNOWN):
            raise ContractError(w.UNAVAILABLE)
        raise ContractError(w.CONFLICT)
    record = version.registration
    require(
        record.variant.role == profile.role
        and output.sha256 == record.sha256
        and output.size_bytes == record.size
        and (
            not output.HasField("duration_ms") or output.duration_ms == record.variant.duration_ms
        ),
        w.CONFLICT,
    )


def _apply(event: w.Event) -> None:
    require(event.type == "processing.attempt.finished" and event.aggregate_version == 1)
    result = event.job_result
    workflow_id = UUID(event.correlation_id)
    if not Workflow.objects.filter(pk=workflow_id, tenant_id=event.tenant_id).exists():
        raise ContractError(w.UNKNOWN_REFERENCE)
    flow = locked(workflow_id)
    job = flow.jobs.filter(pk=result.attempt.job_id).first()
    if not job:
        raise ContractError(w.UNKNOWN_REFERENCE)
    lease = job.attempts.filter(pk=event.aggregate_id, state__in=ACTIVE).first()
    if not lease:
        raise ContractError(w.CONFLICT)
    require(result.attempt == identity(job, lease), w.CONFLICT)
    require(event.causation_id == str(lease.submitted_id), w.CONFLICT)
    if withdrawn(flow):
        # Commit the tombstone, removal and quarantine together even on late delivery.
        quarantined(
            "inbox." + SUBSCRIPTION,
            EventRoute(event.producer, "django.jobs", flow.tenant_id),
            event.SerializeToString(deterministic=True),
            "WITHDRAWN",
        )
        return
    sent = EventRecord.objects.filter(mailbox=OUTBOX, event_id=lease.submitted_id).first()
    if sent is None:
        raise ContractError(w.UNKNOWN_REFERENCE)
    require(sent.state == "done", w.UNAVAILABLE)
    request = w.Event.FromString(sent.frame_bytes())
    require(list(request.job_submitted.inputs) == [ticket(flow.source).ref.message()], w.CONFLICT)
    if result.state == w.SUCCEEDED:
        _output(flow, job, lease, result)
    match_result(request, event, state=ACTIVE_STATES[job.state], now=timezone.now())
    lease.result_id = UUID(event.event_id)
    lease.build_id = UUID(result.build_id)
    lease.completed_at = instant(result.completed_at)
    reason = w.Failure.Name(result.failure) if result.failure else ""
    finish(
        flow, job, lease, State(w.JobState.Name(result.state)), reason, retryable=result.retryable
    )


async def consume(service: str, port: EventConsumer) -> bool:
    if service not in SERVICES:
        raise ValueError("Unsupported processing route")
    return await consume_one(
        SUBSCRIPTION, EventRoute(service, "django.jobs", PLATFORM), port, _apply
    )
