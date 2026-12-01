"""Broka Redis Streams binding. Broker ACLs authenticate the fixed stream's producer."""

import asyncio
import os
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import UUID, uuid4

from django.core.exceptions import ImproperlyConfigured
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError, ResponseError

from config import environment as env
from integrations.control import utcnow
from integrations.event_routes import EventRoute, subscriber_name
from integrations.validation import ContractError, MachinePeer, decode_event
from nutmegs.contracts.v1 import services_pb2 as w

TRANSPORT = Path(__file__).resolve().parents[1] / "event_transport"
INTERPRETER = TRANSPORT / ".venv/bin/python"


def configured_route() -> EventRoute:
    tenant = env.value("EVENT_TENANT")
    try:
        route = EventRoute(
            env.value("EVENT_PRODUCER"),
            env.value("EVENT_AUDIENCE"),
            None if tenant == "global" else UUID(tenant),
        )
        route.peer
    except ValueError:
        raise env.invalid("EVENT_TENANT", "or service binding is invalid") from None
    return route


def transport_url(name: str) -> str:
    secure = os.environ.get("DJANGO_SETTINGS_MODULE") not in (
        "config.settings.test",
        "config.settings.development",
    )
    # Even in development, event traffic requires an explicit destination.
    if not any(env.PREFIX + name + suffix in os.environ for suffix in ("", "_FILE")):
        raise env.invalid(name, "is required")
    url = env.kv_url(name, secure)
    if secure and (not urlsplit(url).username or urlsplit(url).username == "default"):
        raise env.invalid(name, "requires a named broker ACL identity")
    if url.startswith("rediss://"):
        url += "?" + urlencode(
            {
                "ssl_cert_reqs": "required",
                "ssl_check_hostname": "true",
                "ssl_ca_certs": env.ca_file(),
            }
        )
    return url


class BrokaPublisher:
    def __init__(self, route: EventRoute, url: str):
        if not INTERPRETER.is_file():
            raise ImproperlyConfigured(
                "Install the isolated Broka event transport in the events profile"
            )
        self.route = route
        self._url = url

    async def publish(self, frame: bytes, *, audience: str, timeout: float) -> None:
        event = decode_event(frame, self.route.peer, audience=audience, now=utcnow())
        if not 0 < timeout <= 2:
            raise ContractError(w.BAD_INPUT)
        # Only the broker credential crosses the process boundary. No shell or payload in argv.
        child = await asyncio.create_subprocess_exec(
            str(INTERPRETER),
            "-I",
            str(TRANSPORT / "publish.py"),
            self.route.key,
            event.event_id,
            env={"BROKA_STREAM_URL": self._url},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(timeout):
                await child.communicate(frame)
        finally:
            if child.returncode is None:
                try:
                    child.kill()
                except ProcessLookupError:
                    pass
                await child.wait()
        if child.returncode:
            raise ContractError(w.UNAVAILABLE)


class StreamDelivery:
    def __init__(self, reader: "StreamReader", entry: bytes, frame: bytes):
        self.reader = reader
        self.entry = entry
        self.frame = frame

    @property
    def peer(self) -> MachinePeer:
        return self.reader.route.peer

    async def acknowledge(self) -> None:
        try:
            async with asyncio.timeout(2), self.reader.client() as client:
                await client.xack(self.reader.route.key, self.reader.subscription, self.entry)
        except RedisError, OSError, TimeoutError:
            raise ContractError(w.UNAVAILABLE) from None

    async def retry(self) -> None:
        # Keep the original stream entry in the pending list. XAUTOCLAIM recovers it.
        return

    async def quarantine(self, reason: w.Failure) -> None:
        await self.acknowledge()


class StreamReader:
    """Bounded pull/settle operations on the same stream layout used by Broka's RedisEngine."""

    def __init__(self, route: EventRoute, subscription: str, url: str):
        self.route = route
        self.subscription = subscriber_name(subscription)
        self._url = url
        self.member = str(uuid4())
        self.claim_cursor = b"0-0"

    def client(self) -> Redis:
        return Redis.from_url(
            self._url,
            socket_connect_timeout=1,
            socket_timeout=2,
            retry=Retry(NoBackoff(), 0),
            protocol=2,
            legacy_responses=False,
        )

    async def receive(self, audience: str, *, timeout: float) -> StreamDelivery | None:
        if audience != self.route.audience:
            raise ContractError(w.DENIED)
        if not 0 < timeout <= 2:
            raise ContractError(w.BAD_INPUT)
        polling = False
        try:
            async with asyncio.timeout(timeout), self.client() as client:
                try:
                    await client.xgroup_create(
                        self.route.key, self.subscription, id="0-0", mkstream=True
                    )
                except ResponseError as exc:
                    if not str(exc).startswith("BUSYGROUP"):
                        raise
                cursor, entries, *_ = await client.xautoclaim(
                    self.route.key,
                    self.subscription,
                    self.member,
                    30_000,
                    self.claim_cursor,
                    count=1,
                )
                self.claim_cursor = cursor
                if not entries:
                    polling = True
                    batches = await client.xreadgroup(
                        self.subscription,
                        self.member,
                        {self.route.key: ">"},
                        count=1,
                        block=max(1, int(timeout * 1000)),
                    )
                    if not batches:
                        return None
                    if not isinstance(batches, dict):
                        raise ContractError(w.UNAVAILABLE)
                    entries = batches[self.route.key.encode()]
                entry, fields = entries[0]
                # No transport headers or claimed sender fields are trusted as credentials.
                return StreamDelivery(self, entry, fields.get(b"payload", b""))
        except TimeoutError:
            if polling:
                return None
            raise ContractError(w.DEADLINE_EXCEEDED) from None
        except RedisError, OSError:
            raise ContractError(w.UNAVAILABLE) from None


def configured_publisher() -> BrokaPublisher:
    if env.value("EVENT_MODE") != "publish":
        raise env.invalid("EVENT_MODE", "must be publish for a dispatcher")
    return BrokaPublisher(configured_route(), transport_url("EVENT_PUBLISH_URL"))


def configured_reader(subscription: str) -> StreamReader:
    if env.value("EVENT_MODE") != "consume":
        raise env.invalid("EVENT_MODE", "must be consume for a subscriber")
    return StreamReader(configured_route(), subscription, transport_url("EVENT_CONSUME_URL"))
