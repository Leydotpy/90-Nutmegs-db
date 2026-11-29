"""Offline review probes. Run only in the isolated provider environment in the review packet."""

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from pathlib import Path

from broka import Broker, Delivery, event
from broka.engines.memory import MemoryEngine
from broka.registry import EngineRegistry, create_default_registry
from google.protobuf import json_format
from pycflare.media.stream import StreamWebhookVerifier

from nutmegs.contracts.v1 import services_pb2 as wire


@event("review.contract", version=1)
@dataclass(frozen=True, slots=True)
class ReviewFrame:
    frame_hex: str


async def memory_roundtrip() -> None:
    path = Path(__file__).parents[2] / "contracts/v1/examples/identity.json"
    original = json_format.Parse(path.read_text(), wire.Event()).SerializeToString()
    received = asyncio.get_running_loop().create_future()

    async def handle(delivery: Delivery[ReviewFrame]) -> None:
        received.set_result(bytes.fromhex(delivery.message.frame_hex))

    registry = EngineRegistry()
    registry.register(MemoryEngine)
    async with Broker.from_config({"engine": "memory"}, registry=registry) as broker:
        await broker.subscribe("review.*", handle)
        await broker.publish(ReviewFrame(original.hex()))
        assert await asyncio.wait_for(received, 2) == original
    print("Explicit Broka memory engine delivered the example frame byte-for-byte")


def engine_lookup() -> None:
    try:
        create_default_registry()
    except ModuleNotFoundError as error:
        assert error.name == "pyev"
        print("Broka default engine discovery stopped at the missing pyev namespace")
    else:
        raise AssertionError("Reassess the documented default engine limitation")


def signed_callback() -> None:
    key = secrets.token_bytes(32)
    body = b'{"synthetic":true}'
    at = 1_800_000_000
    verifier = StreamWebhookVerifier(key)
    signed = hmac.new(key, str(at).encode() + b"." + body, hashlib.sha256).hexdigest()
    header = f"time={at},sig1={signed}"
    assert verifier.verify(body, header, now=at)
    assert not verifier.verify(body + b" ", header, now=at)
    assert not verifier.verify(body, header, now=at + 301)
    print("pycflare verified the synthetic callback and rejected changed bytes and expired time")


if __name__ == "__main__":
    asyncio.run(memory_roundtrip())
    engine_lookup()
    signed_callback()
