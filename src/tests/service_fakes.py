"""Transport fixtures for contract conformance. The runtime image excludes this package."""

from collections import deque
from dataclasses import dataclass

from integrations.validation import ContractError, MachinePeer
from nutmegs.contracts.v1 import services_pb2 as w


@dataclass
class MemoryDelivery:
    frame: bytes
    peer: MachinePeer
    broker: "MemoryTransport"
    settled: bool = False

    def settle(self):
        if self.settled:
            raise ContractError(w.CONFLICT)
        self.settled = True

    async def acknowledge(self):
        self.settle()

    async def retry(self):
        self.settle()
        self.broker.queue.append((self.frame, self.peer))

    async def quarantine(self, reason):
        self.settle()
        self.broker.quarantined.append(reason)


class MemoryTransport:
    def __init__(self, peer: MachinePeer, capacity: int = 4):
        self.peer = peer
        self.capacity = capacity
        self.queue: deque[tuple[bytes, MachinePeer]] = deque()
        self.quarantined: list[w.Failure] = []

    async def publish(self, frame: bytes, *, audience: str, timeout: float):
        if audience != self.peer.audience:
            raise ContractError(w.DENIED)
        if len(self.queue) >= self.capacity:
            raise ContractError(w.OVER_CAPACITY)
        self.queue.append((frame, self.peer))

    async def receive(self, audience, *, timeout):
        if audience != self.peer.audience:
            raise ContractError(w.DENIED)
        if not self.queue:
            return None
        return MemoryDelivery(*self.queue.popleft(), self)


class FixtureControl:
    def __init__(self, expected: w.ControlQuery, reply: w.ControlReply, responder: MachinePeer):
        self.expected = expected
        self.reply = reply
        self.responder = responder
        self.calls = 0

    async def inspect(self, service, request, *, timeout):
        self.calls += 1
        if not 0 < timeout <= 2 or self.expected != request or service != self.responder.service:
            raise ContractError(w.BAD_INPUT)
        return self.reply, self.responder


class FixtureCommands:
    def __init__(self, expected: w.ControlCommand, reply: w.CommandReply, responder: MachinePeer):
        self.expected = expected
        self.reply = reply
        self.responder = responder
        self.calls = 0

    async def apply(self, service, command, *, timeout):
        self.calls += 1
        if command != self.expected or service != self.responder.service or not 0 < timeout <= 2:
            raise ContractError(w.CONFLICT)
        return self.reply, self.responder
