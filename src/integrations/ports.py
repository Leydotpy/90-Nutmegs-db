"""Django-owned ports. Transport adapters deliver opaque bounded frames and authenticated peers."""

import asyncio
from typing import Protocol

from integrations.control import utcnow
from integrations.validation import (
    MAX_RPC_TIME,
    ContractError,
    MachinePeer,
    instant,
    require,
    validate_event,
)
from nutmegs.contracts.v1 import services_pb2 as w


class EventPublisher(Protocol):
    async def publish(self, frame: bytes, *, audience: str, timeout: float) -> None:
        """Acknowledge broker acceptance only. An ambiguous outcome can be redelivered."""
        ...


async def publish_event(
    port: EventPublisher, event: w.Event, peer: MachinePeer, *, timeout: float = 2.0
) -> None:
    now = utcnow()
    validate_event(event, peer, now=now)
    require(0 < timeout <= MAX_RPC_TIME.total_seconds())
    if event.WhichOneof("payload") == "job_submitted":
        remaining = (instant(event.job_submitted.deadline) - now).total_seconds()
        require(remaining > 0, w.DEADLINE_EXCEEDED)
        timeout = min(timeout, remaining)
    try:
        async with asyncio.timeout(timeout):
            await port.publish(
                event.SerializeToString(deterministic=True), audience=peer.audience, timeout=timeout
            )
    except TimeoutError:
        raise ContractError(w.DEADLINE_EXCEEDED) from None
    except OSError:
        raise ContractError(w.UNAVAILABLE) from None


class Delivery(Protocol):
    """One bounded frame and the originating peer established by the transport."""

    @property
    def frame(self) -> bytes: ...
    @property
    def peer(self) -> MachinePeer: ...
    async def acknowledge(self) -> None:
        """Called only after the consumer's durable commit."""
        ...

    async def retry(self) -> None: ...
    async def quarantine(self, reason: w.Failure) -> None: ...


class EventConsumer(Protocol):
    async def receive(self, audience: str, *, timeout: float) -> Delivery | None:
        """Return one delivery, or None when the bounded poll expires."""
        ...
