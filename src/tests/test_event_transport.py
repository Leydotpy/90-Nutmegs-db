"""End-to-end test with an owned Valkey process or disposable Docker container."""

import os
import secrets
import socket
import subprocess
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from asgiref.sync import async_to_sync
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import transaction
from django.test import TransactionTestCase
from django.utils import timezone
from redis import Redis, RedisError
from redis.exceptions import NoPermissionError

from domains.events.inbox import consume_one
from domains.events.models import EventRecord
from domains.events.outbox import claim, dispatch_one, enqueue
from integrations.broka import configured_publisher, configured_reader
from integrations.validation import ContractError
from tests.runtime_fixture import create
from tests.test_events import IDENTITY, identity


class PrivateBroker:
    def __init__(self, folder):
        self.folder = Path(folder)
        create(self.folder)
        self.binary = os.environ.get("GREENFIELD_TEST_VALKEY_SERVER")
        self.name = "dj05-test-" + uuid4().hex[:12]
        self.process = None
        self.created = False
        self.writer, self.reader = secrets.token_hex(24), secrets.token_hex(24)
        port_path = "/data" if not self.binary else str(self.folder)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        fixture_dir = str(self.folder) if self.binary else "/run"
        common = "+ping +hello +client|setinfo"
        self.mounts = ("server.key", "server.crt", "ca.crt", "streams.acl", "events.conf")
        (self.folder / "streams.acl").write_text(
            "user default off\n"
            f"user writer on >{self.writer} ~{IDENTITY.key} {common} +xadd\n"
            f"user reader on >{self.reader} ~{IDENTITY.key} {common} +xgroup|create +xreadgroup +xautoclaim +xack\n"
        )
        (self.folder / "events.conf").write_text(
            f"bind {'127.0.0.1' if self.binary else '0.0.0.0'}\nport 0\ntls-port {self.port}\ntls-auth-clients no\ntls-cert-file {fixture_dir}/server.crt\n"
            f"tls-key-file {fixture_dir}/server.key\ntls-ca-cert-file {fixture_dir}/ca.crt\n"
            f"aclfile {fixture_dir}/streams.acl\ndir {port_path}\nappendonly yes\nappendfsync always\nmaxmemory-policy noeviction\n"
        )
        for filename in self.mounts:
            (self.folder / filename).chmod(0o444)

    def url(self, user):
        password = self.writer if user == "writer" else self.reader
        return f"rediss://{user}:{password}@127.0.0.1:{self.port}/0"

    def docker(self, *args):
        subprocess.run(["docker", *args], check=True, capture_output=True, timeout=90)

    def start(self):
        if self.binary:
            self.process = subprocess.Popen(
                [self.binary, str(self.folder / "events.conf")],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif self.created:
            self.docker("start", self.name)
        else:
            mounts = [
                argument
                for file in self.mounts
                for argument in ("-v", f"{self.folder / file}:/run/{file}:ro")
            ]
            self.docker(
                "run",
                "-d",
                "--name",
                self.name,
                "-p",
                f"127.0.0.1:{self.port}:{self.port}",
                *mounts,
                "valkey/valkey:8.1.12",
                "valkey-server",
                "/run/events.conf",
            )
            self.created = True
        for _ in range(75):
            try:
                with Redis.from_url(
                    self.url("writer"),
                    ssl_ca_certs=str(self.folder / "ca.crt"),
                    socket_connect_timeout=0.2,
                    socket_timeout=0.5,
                ) as client:
                    if client.ping():
                        return
            except RedisError, OSError:
                time.sleep(0.1)
        raise AssertionError("Isolated TLS event broker did not become ready")

    def stop(self):
        if self.binary and self.process:
            self.process.terminate()
            self.process.wait(timeout=8)
            self.process = None
        elif self.created:
            self.docker("stop", "-t", "8", self.name)

    def close(self):
        if self.binary:
            self.stop()
        elif self.created:
            self.docker("rm", "-f", "-v", self.name)


class RealBrokerTests(TransactionTestCase):
    def test_outage_restart_duplicate_publish_and_recovery_with_distinct_workloads(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        broker = PrivateBroker(folder.name)
        self.addCleanup(broker.close)
        broker.start()
        config = {
            "GREENFIELD_EVENT_PRODUCER": IDENTITY.producer,
            "GREENFIELD_EVENT_AUDIENCE": IDENTITY.audience,
            "GREENFIELD_EVENT_TENANT": "global",
            "GREENFIELD_EVENT_MODE": "publish",
            "GREENFIELD_EVENT_PUBLISH_URL": broker.url("writer"),
            "GREENFIELD_EVENT_CONSUME_URL": broker.url("reader"),
            "GREENFIELD_CA_FILE": str(broker.folder / "ca.crt"),
        }
        with patch.dict(os.environ, config):
            pub = configured_publisher()
            with patch.dict(os.environ, {"GREENFIELD_EVENT_MODE": "consume"}):
                sub = configured_reader("lifecycle")
            with Redis.from_url(sub._url) as direct_reader:
                with self.assertRaises(NoPermissionError):
                    direct_reader.xadd(IDENTITY.key, {"payload": b"denied"})
            with Redis.from_url(pub._url) as direct_writer:
                with self.assertRaises(NoPermissionError):
                    direct_writer.xadd("outside-test-route", {"payload": b"denied"})
            broker.stop()
            event = identity()
            with transaction.atomic():
                record = enqueue(event, IDENTITY)
            call_command("dispatch_events", once=True)
            row = EventRecord.objects.get(pk=record)
            self.assertEqual((row.state, row.attempts), ("pending", 1))
            self.assertIn(row.reason, ("UNAVAILABLE", "DEADLINE_EXCEEDED"))
            broker.start()
            EventRecord.objects.filter(pk=record).update(available_at=timezone.now())
            ambiguous = claim(IDENTITY)
            async_to_sync(pub.publish)(ambiguous.frame, audience=IDENTITY.audience, timeout=2)
            # The dispatcher died after broker acceptance and before recording success.
            EventRecord.objects.filter(pk=record).update(
                lease_until=timezone.now() - timedelta(seconds=1)
            )
            self.assertTrue(async_to_sync(dispatch_one)(IDENTITY, pub))
            broker.stop()
            broker.start()

            def effect(message):
                Group.objects.create(name=message.event_id)

            # A reader died before settlement. The original entry stays pending on its consumer group.
            unsettled = async_to_sync(sub.receive)(IDENTITY.audience, timeout=1)
            self.assertEqual(unsettled.frame, ambiguous.frame)
            with self.assertRaisesRegex(ContractError, "DENIED"):
                async_to_sync(sub.receive)("django.live", timeout=1)
            async_to_sync(unsettled.retry)()
            async_to_sync(consume_one)("lifecycle", IDENTITY, sub, effect)
            # The pending original can be redelivered after the worker's acknowledgement was lost.
            time.sleep(30.1)
            with patch.dict(os.environ, {"GREENFIELD_EVENT_MODE": "consume"}):
                replacement = configured_reader("lifecycle")
            self.assertTrue(async_to_sync(consume_one)("lifecycle", IDENTITY, replacement, effect))
            self.assertFalse(
                async_to_sync(consume_one)("lifecycle", IDENTITY, replacement, effect, timeout=0.1)
            )
            self.assertEqual(Group.objects.filter(name=event.event_id).count(), 1)
            self.assertEqual(
                EventRecord.objects.filter(event_id=event.event_id, state="done").count(), 2
            )
