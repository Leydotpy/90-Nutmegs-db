"""Immediate storage and live intents. Product authorization precedes construction."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol

from integrations.control import control_deadline, exchange, utcnow
from integrations.registry import READERS, VERSION
from integrations.validation import (
    ContractError,
    MachinePeer,
    bounded,
    capability,
    identifier,
    instant,
    known,
    object_revision,
    require,
)
from nutmegs.contracts.v1 import services_pb2 as w

GRANT_OPERATIONS = frozenset({w.STORAGE_UPLOAD, w.STORAGE_DELIVER, w.LIVE_ADMIT})


class CommandTransport(Protocol):
    async def apply(
        self, service: str, command: w.ControlCommand, *, timeout: float
    ) -> tuple[w.CommandReply, MachinePeer]:
        """Use the stable request ID to reconcile an ambiguous acknowledgement."""
        ...


def validate_command(
    command: w.ControlCommand, caller: MachinePeer, service: str, *, now: datetime
) -> timedelta:
    remaining = control_deadline(command, now)
    op = command.capability.operation
    require(capability(command.capability) == service, w.DENIED)
    caller.authorize(
        READERS[service], service, f"apply.{w.Operation.Name(op).lower()}", command.tenant_id
    )
    kind = command.WhichOneof("target")
    if kind == "storage":
        require(
            op in (w.STORAGE_UPLOAD, w.STORAGE_DELIVER, w.STORAGE_RECONCILE, w.STORAGE_DELETE),
            w.UNSUPPORTED,
        )
        intent = command.storage
        object_revision(intent.object)
        if op == w.STORAGE_UPLOAD:
            require(intent.use == w.WRITE_INGRESS and intent.max_bytes > 0)
        elif op == w.STORAGE_DELIVER:
            require(
                intent.use in (w.READ_PREVIEW, w.READ_STREAM, w.READ_DOWNLOAD)
                and intent.max_bytes == 0
            )
        else:
            require(intent.use == 0 and intent.max_bytes == 0)
        grant = intent.grant_until
        has_grant = intent.HasField("grant_until")
    elif kind == "broadcast":
        require(op in (w.LIVE_SCHEDULE, w.LIVE_ADMIT, w.LIVE_SET_ROLE), w.UNSUPPORTED)
        broadcast = command.broadcast
        identifier(broadcast.broadcast_id)
        require(broadcast.version > 0)
        if op == w.LIVE_SCHEDULE:
            require(
                not broadcast.HasField("participant_id")
                and broadcast.role == 0
                and broadcast.HasField("scheduled_for")
            )
            instant(broadcast.scheduled_for)
        else:
            identifier(broadcast.participant_id)
            known(broadcast.role, w.LiveRole.values())
            require(not broadcast.HasField("scheduled_for"))
        grant = broadcast.grant_until
        has_grant = broadcast.HasField("grant_until")
    else:
        raise ContractError(w.BAD_INPUT)
    require(has_grant == (op in GRANT_OPERATIONS))
    if has_grant:
        require(timedelta(0) < instant(grant) - now <= timedelta(minutes=5))
    return remaining


async def apply_control(
    transport: CommandTransport,
    service: str,
    command: w.ControlCommand,
    caller: MachinePeer,
    *,
    clock: Callable[[], datetime] = utcnow,
) -> w.CommandReply:
    remaining = validate_command(command, caller, service, now=clock())
    reply, responder = await exchange(
        remaining,
        command.deadline,
        clock,
        lambda seconds: transport.apply(service, command, timeout=seconds),
    )
    op = command.capability.operation
    responder.authorize(
        service, caller.service, f"reply.{w.Operation.Name(op).lower()}", command.tenant_id
    )
    bounded(reply)
    require(reply.schema_version == VERSION, w.UNSUPPORTED)
    require(
        reply.request_id == command.request_id and reply.tenant_id == command.tenant_id, w.DENIED
    )
    outcome = reply.WhichOneof("outcome")
    if outcome == "error":
        known(reply.error, w.Failure.values())
        raise ContractError(reply.error)
    if op in GRANT_OPERATIONS:
        require(
            outcome == "grant"
            and 0 < len(reply.grant.value) <= 8192
            and reply.grant.HasField("expires_at")
        )
        limit = (
            command.storage.grant_until if service == "storage" else command.broadcast.grant_until
        )
        require(clock() < instant(reply.grant.expires_at) <= instant(limit), w.DENIED)
    else:
        require(outcome == "applied")
    return reply
