"""Use the pinned SDK with synthetic credentials and simulated provider I/O only."""

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.test import TransactionTestCase
from django.utils import timezone
from pycflare.media import ImagesClient, StreamClient
from pycflare.storage import R2Client, R2Settings

from domains.media.delivery import PublicVariant
from domains.media.intents import ticket
from domains.media.lifecycle import notify_stream, reconcile
from domains.media.models import Notification, Registration, Role, State
from domains.media.ports import Mismatch, Unavailable
from integrations.cloudflare import (
    Cloudflare,
    PublicArtwork,
    PublicObjects,
    Safeguards,
    StreamCallbacks,
)
from integrations.commands import validate_command
from integrations.validation import ContractError, MachinePeer
from integrations.wiring import production_adapter
from nutmegs.contracts.v1 import services_pb2 as wire
from tests.test_media import ART, AUDIO, VIDEO, MediaFixture


class StorageTests(MediaFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.settings = R2Settings(
            account_id="example",
            access_key_id=secrets.token_hex(16),
            secret_access_key=secrets.token_hex(32),
            bucket_name="private-tests",
            connect_timeout=1,
            read_timeout=1,
        )
        self.remote = Mock(account_id="example")
        self.s3 = Mock()
        self.controls = Mock(spec=Safeguards)
        self.controls.admit.return_value = True
        self.adapter = Cloudflare(
            self.store.namespace,
            R2Client(self.settings, s3_client=self.s3),
            ImagesClient(self.remote),
            StreamClient(self.remote),
            self.controls,
        )

    def test_real_local_r2_signing_exact_key_mime_ceiling_and_gaps(self):
        request = ticket(self.reserve().version)
        client = R2Client(self.settings)
        self.addCleanup(client.close)
        self.adapter.objects = client
        signed = self.adapter.issue(request, timeout=2)
        parts = urlsplit(signed.transfer.url)
        self.assertEqual(parts.hostname, "example.r2.cloudflarestorage.com")
        self.assertEqual(parts.path, "/private-tests/" + request.resource)
        params = parse_qs(parts.query)
        self.assertIn("content-type", params["X-Amz-SignedHeaders"][0])
        self.assertLessEqual(int(params["X-Amz-Expires"][0]), 300)
        self.assertNotIn("X-Amz-Signature", repr(signed.transfer))
        self.assertLessEqual(signed.transfer.expires_at, request.expires_at)
        with self.assertRaises(Mismatch):
            self.adapter.issue(replace(request, resource="another"), timeout=2)
        self.controls.admit.return_value = False
        with self.assertRaises(Unavailable):
            self.adapter.issue(request, timeout=2)
        with self.assertRaises(ImproperlyConfigured):
            production_adapter("storage")

    def test_r2_head_and_user_metadata_cannot_supply_the_checksum(self):
        item = self.issued()
        request = ticket(item.version)
        self.s3.head_object.return_value = {
            "ContentLength": request.size,
            "ETag": AUDIO.sha256,
            "Metadata": {"sha256": AUDIO.sha256},
        }
        self.controls.attest.return_value = None
        self.assertIsNone(self.adapter.inspect(request, timeout=2))
        self.controls.attest.return_value = self.store.answer
        self.assertEqual(self.adapter.inspect(request, timeout=2), self.store.answer)
        self.s3.head_object.return_value["ContentLength"] += 1
        with self.assertRaises(Mismatch):
            self.adapter.inspect(request, timeout=2)
        self.controls.fenced.return_value = False
        with self.assertRaises(Unavailable):
            self.adapter.remove(request, "generation-1", uuid4(), timeout=2)
        self.s3.delete_object.assert_not_called()
        self.controls.fenced.return_value = True
        self.controls.absent.side_effect = [False, True]
        self.assertTrue(self.adapter.remove(request, "generation-1", uuid4(), timeout=2))
        self.s3.delete_object.assert_called_once_with(Bucket="private-tests", Key=request.resource)

    def test_images_one_use_private_and_stream_creator_uploads(self):
        image = ticket(self.reserve(ART).version)
        self.remote.request.return_value = {
            "id": "image-1",
            "uploadURL": "https://upload.imagedelivery.net/one",
        }
        allocation = self.adapter.issue(image, timeout=2)
        self.assertEqual(allocation.resource, "image-1")
        options = self.remote.request.call_args.kwargs
        self.assertIn("requireSignedURLs", str(options["files"]))
        self.assertNotIn("image-1", str(options["files"]))
        self.assertFalse(options["idempotent"])
        self.remote.request.return_value = {
            "id": "image-1",
            "creator": str(image.id),
            "requireSignedURLs": False,
            "draft": False,
        }
        with self.assertRaises(Mismatch):
            self.adapter.inspect(replace(image, resource="image-1"), timeout=2)
        self.controls.attest.assert_not_called()

        video = ticket(self.reserve(replace(VIDEO, size=12000)).version)
        self.remote.request.return_value = {
            "uid": "small",
            "uploadURL": "https://upload.videodelivery.net/one",
        }
        reply = self.adapter.issue(video, timeout=2)
        body = self.remote.request.call_args.kwargs["json"]
        self.assertEqual((reply.transfer.method, reply.resource), ("POST", "small"))
        self.assertTrue(body["requireSignedURLs"])
        self.assertEqual(body["creator"], str(video.id))
        self.assertIn("expiry", body)

    def test_stream_tus_length_creator_signed_delivery_and_redaction(self):
        request = ticket(self.reserve(VIDEO).version)
        self.remote.request_raw.return_value = SimpleNamespace(
            headers={"location": "https://upload.videodelivery.net/tus", "stream-media-id": "large"}
        )
        response = self.adapter.issue(request, timeout=2)
        self.assertEqual(response.transfer.method, "TUS")
        options = self.remote.request_raw.call_args.kwargs
        self.assertEqual(options["params"], {"direct_user": "true"})
        self.assertEqual(options["headers"]["Upload-Length"], str(VIDEO.size))
        self.assertIn("requiresignedurls", options["headers"]["Upload-Metadata"])
        self.assertEqual(options["headers"]["Upload-Creator"], str(request.id))
        self.assertFalse(options["idempotent"])
        self.remote.request_raw.side_effect = TimeoutError("sensitive session data")
        with self.assertRaises(Unavailable) as raised:
            self.adapter.issue(request, timeout=2)
        self.assertNotIn("sensitive", str(raised.exception))

    def test_stream_callbacks_require_live_raw_signature_and_exact_resource(self):
        key = secrets.token_bytes(32)
        verifier = StreamCallbacks(self.store.namespace, key)
        item = self.issued(VIDEO)
        raw = json.dumps({"uid": self.store.resource, "creator": str(item.pk)}).encode()

        def signature(body, age=0):
            at = int(time.time()) - age
            signed = hmac.new(key, str(at).encode() + b"." + body, hashlib.sha256).hexdigest()
            return f"time={at},sig1={signed}"

        bad = json.dumps({"uid": "foreign", "creator": str(item.pk)}).encode()
        for body, header in [
            (raw, "forged"),
            (raw + b" ", signature(raw)),
            (raw, signature(raw, 301)),
            (bad, signature(bad)),
            (b"[]", signature(b"[]")),
        ]:
            with self.assertRaises(PermissionDenied):
                notify_stream(verifier, body, header)
        self.assertFalse(Notification.objects.exists())
        self.assertTrue(notify_stream(verifier, raw, signature(raw)))
        self.assertFalse(notify_stream(verifier, raw, signature(raw)))
        self.assertFalse(Registration.objects.exists())
        self.assertEqual(
            reconcile(self.editor, self.target, item.pk, self.store).state, State.READY
        )
        self.assertIsNotNone(Notification.objects.get().handled_at)
        self.assertFalse(notify_stream(verifier, raw, signature(raw)))
        self.assertEqual(Notification.objects.count(), 1)

    def test_public_copies_require_separate_approval_and_an_approved_origin(self):
        ref = ticket(self.reserve().version).ref
        variant = PublicVariant(ref, uuid4(), Role.RENDITION, AUDIO.sha256)
        public = replace(self.settings, public_base_url="https://media.example.invalid")
        client = R2Client(public)
        objects = PublicObjects(client, lambda item: item == variant)
        url = objects.resolve(variant, timeout=2).url
        self.assertEqual(url, f"https://media.example.invalid/published/{variant.variant_id}")
        with self.assertRaises(PermissionDenied):
            objects.resolve(replace(variant, variant_id=uuid4()), timeout=2)
        with self.assertRaises(ValueError):
            PublicObjects(R2Client(self.settings), lambda _: True)
        art = replace(variant, role=Role.ARTWORK)
        public_art = PublicArtwork("account", lambda _: "public-copy")
        self.assertEqual(
            public_art.resolve(art, timeout=2).url,
            "https://imagedelivery.net/account/public-copy/cover",
        )
        with self.assertRaises(PermissionDenied):
            PublicArtwork("account", lambda _: None).resolve(art, timeout=2)

    def test_wire_reference_reuses_dj04_scope_and_grant_ceiling(self):
        request = ticket(self.reserve().version)
        tenant = str(request.ref.tenant_id)
        now = timezone.now()
        command = wire.ControlCommand(
            schema_version=1,
            request_id=str(request.id),
            tenant_id=tenant,
            capability=wire.Capability(operation=wire.STORAGE_UPLOAD, profile_version=1),
            storage=request.upload(),
        )
        command.deadline.FromDatetime(now + timedelta(seconds=1))
        peer = MachinePeer(
            "django.media", "storage", frozenset({"apply.storage_upload"}), frozenset({tenant})
        )
        validate_command(command, peer, "storage", now=now)
        self.assertEqual(command.storage.object.object_id, str(request.ref.object_id))
        self.assertNotIn(request.resource.encode(), command.SerializeToString())
        command.tenant_id = str(uuid4())
        with self.assertRaises(ContractError):
            validate_command(command, peer, "storage", now=now)
        command.tenant_id = tenant
        command.storage.grant_until.FromDatetime(now + timedelta(minutes=6))
        with self.assertRaises(ContractError):
            validate_command(command, peer, "storage", now=now)
