"""One bounded publish in the Broka-only environment. Standard input carries the binary frame."""

import asyncio
import os
import sys

from broka.engines.base import EnginePublishContext
from broka.engines.redis import RedisEngine


async def main() -> bool:
    stream, message_id = sys.argv[1:]
    frame = sys.stdin.buffer.read(65537)
    if not 0 < len(frame) <= 65536:
        return False
    # Explicit engine construction uses the published interface and bypasses plugin discovery.
    engine = RedisEngine({"url": os.environ["BROKA_STREAM_URL"], "mode": "streams"})
    async with asyncio.timeout(2):
        await engine.connect()
        try:
            receipt = await engine.publish(
                stream, frame, EnginePublishContext(message_id=message_id)
            )
            return bool(receipt.accepted and receipt.transport_id)
        finally:
            await engine.disconnect()


if __name__ == "__main__":
    try:
        accepted = asyncio.run(main())
    except Exception:
        # Provider exceptions can contain connection information. The caller records a safe code.
        accepted = False
    sys.exit(0 if accepted else 1)
