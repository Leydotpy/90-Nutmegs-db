"""Map a locked job to the reviewed v1 request or cancellation."""

from uuid import uuid4

from asgiref.sync import async_to_sync
from django.utils import timezone

from domains.events.outbox import enqueue
from domains.events.records import outside_transaction
from domains.media.intents import PLATFORM, ticket
from integrations.control import ControlTransport, inspect_control, require_capability
from integrations.event_routes import EventRoute
from integrations.registry import VERSION, capability_owner
from integrations.validation import MAX_RPC_TIME, MachinePeer
from nutmegs.contracts.v1 import services_pb2 as w

from .models import ProcessingAttempt, ProcessingJob, Workflow


def capability(job: ProcessingJob) -> w.Capability:
    return w.Capability(operation=w.Operation.Name(job.operation), profile_version=job.profile)


def identity(job: ProcessingJob, lease: ProcessingAttempt) -> w.Attempt:
    return w.Attempt(
        job_id=str(job.pk),
        attempt_id=str(lease.pk),
        number=lease.number,
        capability=capability(job),
    )


def inspect(port: ControlTransport, job: ProcessingJob, lease: ProcessingAttempt | None) -> str:
    """A negotiated capability permits submission. A snapshot only advances progress."""
    outside_transaction()
    service = capability_owner(job.operation)
    query = w.ControlQuery(schema_version=VERSION, tenant_id=str(PLATFORM), request_id=str(uuid4()))
    if lease is None:
        query.capabilities.SetInParent()
        scope = "inspect.capabilities"
    else:
        query.job.attempt.CopyFrom(identity(job, lease))
        scope = "inspect.job"
    caller = MachinePeer("django.jobs", service, frozenset({scope}), frozenset({str(PLATFORM)}))
    query.deadline.FromDatetime(timezone.now() + MAX_RPC_TIME)
    reply = async_to_sync(inspect_control)(port, service, query, caller)
    if lease is None:
        require_capability(reply.capabilities, capability(job))
        return ""
    return w.JobState.Name(reply.job.state)


def append(
    flow: Workflow, job: ProcessingJob, lease: ProcessingAttempt, *, cancel: bool = False
) -> None:
    """The caller saves the new sequence together with the job state."""
    job.sequence += 1
    route = EventRoute("django.jobs", capability_owner(job.operation), flow.tenant_id)
    event = w.Event(
        schema_version=VERSION,
        producer=route.producer,
        tenant_id=str(flow.tenant_id),
        correlation_id=str(flow.pk),
        aggregate_id=str(job.pk),
        aggregate_type="job",
        aggregate_version=job.sequence,
    )
    if cancel:
        lease.cancel_id = uuid4()
        event.type = "processing.job.cancel_requested"
        event.event_id = str(lease.cancel_id)
        event.causation_id = str(lease.submitted_id)
        event.occurred_at.FromDatetime(timezone.now())
        event.job_cancel_requested.attempt.CopyFrom(identity(job, lease))
    else:
        event.type = "processing.job.submitted"
        event.event_id = str(lease.submitted_id)
        event.occurred_at.FromDatetime(lease.submitted_at)
        event.job_submitted.attempt.CopyFrom(identity(job, lease))
        event.job_submitted.inputs.append(ticket(flow.source).ref.message())
        event.job_submitted.idempotency_key = str(job.pk)
        event.job_submitted.deadline.FromDatetime(lease.expires_at)
    enqueue(event, route)
