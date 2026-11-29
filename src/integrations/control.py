"""Bounded, authenticated point-in-time reads. Responses do not authorize product actions."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from google.protobuf.timestamp_pb2 import Timestamp

from integrations.registry import READERS, VERSION, capability_owner
from integrations.validation import (
    MAX_RPC_TIME,
    ContractError,
    MachinePeer,
    artifact,
    attempt,
    attempt_key,
    bounded,
    capability,
    identifier,
    instant,
    known,
    object_key,
    object_revision,
    require,
)
from nutmegs.contracts.v1 import services_pb2 as w


class ControlTransport(Protocol):
    async def inspect(
        self, service: str, request: w.ControlQuery, *, timeout: float
    ) -> tuple[w.ControlReply, MachinePeer]:
        """Return the reply and the *transport-verified* responder, using a bounded connection."""
        ...


def control_deadline(request: w.ControlQuery | w.ControlCommand, now: datetime) -> timedelta:
    bounded(request)
    require(request.schema_version == VERSION, w.UNSUPPORTED)
    identifier(request.request_id)
    identifier(request.tenant_id)
    require(request.HasField("deadline"))
    remaining = instant(request.deadline) - now
    require(remaining > timedelta(0), w.DEADLINE_EXCEEDED)
    require(remaining <= MAX_RPC_TIME)
    return remaining


def validate_query(
    request: w.ControlQuery, caller: MachinePeer, service: str, *, now: datetime
) -> timedelta:
    remaining = control_deadline(request, now)
    kind = request.WhichOneof("query")
    match kind:
        case "capabilities":
            require(service in READERS, w.UNSUPPORTED)
            reader = READERS[service]
        case "job":
            require(service == attempt(request.job.attempt), w.DENIED)
            reader = "django.jobs"
        case "object":
            object_revision(request.object.object)
            require(service == "storage", w.DENIED)
            reader = "django.media"
        case "live":
            identifier(request.live.broadcast_id)
            require(service == "media.plane", w.DENIED)
            reader = "django.live"
        case _:
            raise ContractError(w.UNSUPPORTED)
    caller.authorize(reader, service, f"inspect.{kind}", request.tenant_id)
    return remaining


def validate_reply(
    request: w.ControlQuery, reply: w.ControlReply, peer: MachinePeer, service: str, reader: str
) -> None:
    bounded(reply)
    kind = request.WhichOneof("query")
    peer.authorize(service, reader, f"reply.{kind}", request.tenant_id)
    require(reply.schema_version == VERSION, w.UNSUPPORTED)
    require(
        reply.request_id == request.request_id and reply.tenant_id == request.tenant_id, w.DENIED
    )
    outcome = reply.WhichOneof("outcome")
    if outcome == "error":
        known(reply.error, w.Failure.values())
        raise ContractError(reply.error)
    require(outcome == kind and kind is not None)
    match outcome:
        case "capabilities":
            offered = reply.capabilities.supported
            require(len(offered) <= 128)
            require(len({(c.operation, c.profile_version) for c in offered}) == len(offered))
            for cap in offered:
                require(cap.operation > 0 and cap.profile_version > 0)
                if cap.operation in w.Operation.values():
                    require(capability_owner(cap.operation) == service, w.DENIED)
        case "job":
            require(attempt_key(reply.job.attempt) == attempt_key(request.job.attempt), w.CONFLICT)
            known(reply.job.state, w.JobState.values())
        case "object":
            artifact(reply.object)
            require(
                object_key(reply.object.object) == object_key(request.object.object), w.CONFLICT
            )
        case "live":
            require(
                reply.live.broadcast_id == request.live.broadcast_id and reply.live.sequence > 0,
                w.CONFLICT,
            )
            known(reply.live.state, w.LiveState.values())


def require_capability(offers: w.Capabilities, required: w.Capability) -> None:
    capability(required)
    require(
        any(
            item.operation == required.operation
            and item.profile_version == required.profile_version
            for item in offers.supported
        ),
        w.UNSUPPORTED,
    )


def utcnow() -> datetime:
    return datetime.now(UTC)


async def inspect_control(
    transport: ControlTransport,
    service: str,
    request: w.ControlQuery,
    caller: MachinePeer,
    *,
    clock: Callable[[], datetime] = utcnow,
) -> w.ControlReply:
    remaining = validate_query(request, caller, service, now=clock())
    reply, responder = await exchange(
        remaining,
        request.deadline,
        clock,
        lambda seconds: transport.inspect(service, request, timeout=seconds),
    )
    validate_reply(request, reply, responder, service, caller.service)
    return reply


async def exchange[T](
    remaining: timedelta,
    deadline: Timestamp,
    clock: Callable[[], datetime],
    call: Callable[[float], Awaitable[T]],
) -> T:
    seconds = remaining.total_seconds()
    try:
        async with asyncio.timeout(seconds):
            response = await call(seconds)
    except TimeoutError:
        raise ContractError(w.DEADLINE_EXCEEDED) from None
    except OSError:
        raise ContractError(w.UNAVAILABLE) from None
    require(clock() < instant(deadline), w.DEADLINE_EXCEEDED)
    return response
