"""Admission checks for small, versioned service messages. No I/O or application state."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from uuid import UUID

from google.protobuf.message import DecodeError, Message
from google.protobuf.timestamp_pb2 import Timestamp

from integrations.registry import (
    EVENTS,
    MAX_ATTEMPTS,
    MAX_OBJECTS,
    MAX_WIRE_BYTES,
    PROCESSORS,
    READERS,
    VERSION,
    capability_owner,
)
from nutmegs.contracts.v1 import services_pb2 as w

RETRYABLE = frozenset({w.UNAVAILABLE, w.OVER_CAPACITY})
MAX_JOB_TIME = timedelta(days=1)
MAX_RPC_TIME = timedelta(seconds=2)
CLOCK_SKEW = timedelta(seconds=30)


class ContractError(ValueError):
    """Safe category for quarantine, transport replies and metrics."""

    def __init__(self, code: w.Failure):
        self.code = code
        super().__init__(w.Failure.Name(code))


def require(condition: bool, code: w.Failure = w.BAD_INPUT) -> None:
    if not condition:
        raise ContractError(code)


@dataclass(frozen=True)
class MachinePeer:
    """Verified workload claims supplied by a trusted adapter outside the wire message."""

    service: str
    audience: str
    scopes: frozenset[str]
    tenants: frozenset[str]

    def authorize(self, service: str, audience: str, scope: str, tenant: str | None) -> None:
        require(
            self.service == service and self.audience == audience and scope in self.scopes, w.DENIED
        )
        if tenant is not None:
            require(tenant in self.tenants, w.DENIED)


def identifier(value: str) -> None:
    try:
        parsed = UUID(value)
    except ValueError:
        raise ContractError(w.BAD_INPUT) from None
    require(parsed.int != 0 and str(parsed) == value)


def instant(value: Timestamp) -> datetime:
    require(0 <= value.nanos < 1_000_000_000 and value.nanos % 1000 == 0)
    try:
        return value.ToDatetime(tzinfo=UTC)
    except OverflowError, ValueError:
        raise ContractError(w.BAD_INPUT) from None


def known(value: int, values: list[int]) -> None:
    require(value != 0 and value in values, w.UNSUPPORTED)


def capability(value: w.Capability) -> str:
    known(value.operation, w.Operation.values())
    require(value.profile_version == 1, w.UNSUPPORTED)
    owner = capability_owner(value.operation)
    require(owner in READERS, w.UNSUPPORTED)
    return owner


def attempt(value: w.Attempt) -> str:
    identifier(value.job_id)
    identifier(value.attempt_id)
    require(1 <= value.number <= MAX_ATTEMPTS)
    owner = capability(value.capability)
    require(owner in PROCESSORS, w.UNSUPPORTED)
    return owner


def attempt_key(value: w.Attempt) -> tuple[str, str, int, int, int]:
    return (
        value.job_id,
        value.attempt_id,
        value.number,
        value.capability.operation,
        value.capability.profile_version,
    )


def object_key(value: w.ObjectRevision) -> tuple[str, int, str]:
    return value.asset_id, value.revision, value.object_id


def object_revision(value: w.ObjectRevision) -> None:
    identifier(value.asset_id)
    identifier(value.object_id)
    require(value.revision > 0)


def artifact(value: w.Artifact) -> None:
    object_revision(value.object)
    require(re.fullmatch(r"[0-9a-f]{64}", value.sha256) is not None)
    known(value.kind, w.ArtifactKind.values())
    require(value.size_bytes > 0)


def bounded(message: Message) -> None:
    require(0 < message.ByteSize() <= MAX_WIRE_BYTES)


def validate_event(event: w.Event, peer: MachinePeer, *, now: datetime) -> None:
    bounded(event)
    rule = EVENTS.get(event.type)
    if rule is None:
        raise ContractError(w.UNSUPPORTED)
    require(event.schema_version == VERSION, w.UNSUPPORTED)
    require(event.WhichOneof("payload") == rule.payload and event.aggregate_type == rule.aggregate)
    identifier(event.event_id)
    identifier(event.correlation_id)
    identifier(event.aggregate_id)
    if event.HasField("causation_id"):
        identifier(event.causation_id)
        require(event.causation_id != event.event_id)
    require(event.aggregate_version > 0 and event.HasField("occurred_at"))
    occurred = instant(event.occurred_at)
    require(occurred - now <= CLOCK_SKEW)
    require(event.HasField("tenant_id") == rule.tenant_scoped)
    if rule.tenant_scoped:
        identifier(event.tenant_id)

    producer, audience = rule.producer, rule.audience
    match rule.payload:
        case "job_submitted":
            request = event.job_submitted
            audience = attempt(request.attempt)
            require(event.aggregate_id == request.attempt.job_id)
            identifier(request.idempotency_key)
            require(1 <= len(request.inputs) <= MAX_OBJECTS)
            for ref in request.inputs:
                object_revision(ref)
            require(len({ref.object_id for ref in request.inputs}) == len(request.inputs))
            require(request.HasField("deadline"))
            require(timedelta(0) < instant(request.deadline) - occurred <= MAX_JOB_TIME)
        case "job_cancel_requested":
            target = event.job_cancel_requested.attempt
            audience = attempt(target)
            require(event.aggregate_id == target.job_id)
        case "job_result":
            result = event.job_result
            producer = attempt(result.attempt)
            require(
                event.aggregate_id == result.attempt.attempt_id and event.HasField("causation_id")
            )
            require(result.HasField("completed_at") and instant(result.completed_at) <= occurred)
            identifier(result.build_id)
            require(result.state in (w.SUCCEEDED, w.FAILED, w.CANCELLED, w.EXPIRED))
            if result.state == w.SUCCEEDED:
                require(1 <= len(result.outputs) <= MAX_OBJECTS and result.failure == 0)
                for output in result.outputs:
                    artifact(output)
                require(len({a.object.object_id for a in result.outputs}) == len(result.outputs))
            else:
                require(not result.outputs)
                if result.state == w.FAILED:
                    known(result.failure, w.Failure.values())
                else:
                    require(
                        result.failure == (w.DEADLINE_EXCEEDED if result.state == w.EXPIRED else 0)
                    )
            require(result.retryable == (result.failure in RETRYABLE))
        case "identity_lifecycle":
            known(event.identity_lifecycle.state, w.AccountState.values())
        case "live_changed":
            known(event.live_changed.state, w.LiveState.values())
        case "recording_completed":
            recording = event.recording_completed
            identifier(recording.attempt_id)
            artifact(recording.recording)
            require(recording.recording.kind in (w.AUDIO, w.VIDEO))
    require(event.producer == producer, w.DENIED)
    peer.authorize(producer, audience, rule.scope, event.tenant_id if rule.tenant_scoped else None)


def decode_event(data: bytes, peer: MachinePeer, *, audience: str, now: datetime) -> w.Event:
    require(peer.audience == audience, w.DENIED)
    require(0 < len(data) <= MAX_WIRE_BYTES)
    try:
        event = w.Event.FromString(data)
    except DecodeError:
        raise ContractError(w.BAD_INPUT) from None
    validate_event(event, peer, now=now)
    return event


class DeliveryOrder(Enum):
    NEXT = "next"
    DUPLICATE = "duplicate"
    STALE = "stale"
    GAP = "gap"


def delivery_order(sequence: int, *, last_applied: int, seen_event: bool) -> DeliveryOrder:
    """Call after authentication and receipt lookup within one tenant, aggregate and producer."""
    require(sequence > 0 and last_applied >= 0)
    if seen_event:
        return DeliveryOrder.DUPLICATE
    if sequence <= last_applied:
        return DeliveryOrder.STALE
    if sequence > last_applied + 1:
        return DeliveryOrder.GAP
    return DeliveryOrder.NEXT


def match_result(
    active_request: w.Event, result: w.Event, *, state: w.JobState, now: datetime
) -> None:
    """Match two admitted events against the currently leased request before verifying bytes."""
    require(
        active_request.WhichOneof("payload") == "job_submitted"
        and result.WhichOneof("payload") == "job_result"
    )
    require(active_request.tenant_id == result.tenant_id, w.DENIED)
    request, report = active_request.job_submitted, result.job_result
    require(
        attempt_key(report.attempt) == attempt_key(request.attempt)
        and result.causation_id == active_request.event_id
        and result.correlation_id == active_request.correlation_id,
        w.CONFLICT,
    )
    require(state in (w.DISPATCHED, w.ACCEPTED, w.RUNNING, w.CANCEL_REQUESTED), w.CONFLICT)
    if report.state == w.CANCELLED:
        require(state == w.CANCEL_REQUESTED, w.CONFLICT)
    completed = instant(report.completed_at)
    require(completed >= instant(active_request.occurred_at), w.CONFLICT)
    require(max(now, completed) < instant(request.deadline), w.DEADLINE_EXCEEDED)
    require(
        not {o.object.object_id for o in report.outputs}.intersection(
            i.object_id for i in request.inputs
        ),
        w.CONFLICT,
    )
