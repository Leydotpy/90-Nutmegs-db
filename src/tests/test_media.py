from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from domains.content.commands import EpisodeDraft, Mandate, ShowDraft
from domains.content.models import Ownership, Show, Visibility
from domains.content.services import Target, create_platform
from domains.media.intents import reserve, ticket
from domains.media.models import (
    Access,
    AssetVersion,
    Kind,
    MediaAsset,
    MediaVariant,
    Product,
    Registration,
    Role,
    State,
    UploadIntent,
)
from domains.media.ports import Allocation, Conflict, Evidence, Format, Transfer, Unavailable, Upload
from domains.media.services import finalise, issue
from tests.test_public_accounts import parallel

AUDIO = Upload(Kind.AUDIO, Role.MASTER, Access.PRIVATE, "audio/mpeg", 100, "a" * 64)
VIDEO = Upload(Kind.VIDEO, Role.MASTER, Access.MEMBERS, "video/mp4", 300_000_000, "b" * 64)
ART = Upload(Kind.IMAGE, Role.ARTWORK, Access.PUBLIC, "image/png", 55, "c" * 64)


class TestStorage:
    namespace = "test-private"

    def __init__(self):
        self.operations = []
        self.resource = "managed-123"
        self.answer = None
        self.after_read = None
        self.deleted = False
        self.failure = None
        self.url = "https://upload.example.invalid/private/one-use"

    def origin(self, product):
        return "upload.example.invalid"

    def check(self, operation, timeout):
        if connection.in_atomic_block or timeout > 2:
            raise AssertionError("unbounded or in transaction")
        self.operations.append(operation)
        if operation == self.failure:
            raise TimeoutError

    def issue(self, request, *, timeout):
        self.check("issue", timeout)
        method = {Product.OBJECT: "PUT", Product.IMAGE: "POST", Product.VIDEO: "TUS"}[request.product]
        return Allocation(
            request.ref, request.resource or self.resource,
            Transfer(method, request.expires_at, self.url),
        )

    def inspect(self, request, *, timeout):
        self.check("inspect", timeout)
        if self.after_read:
            self.after_read()
        return self.answer

    def locate(self, request, *, timeout):
        self.check("locate", timeout)
        return request.resource or self.resource

    def remove(self, request, generation, request_id, *, timeout):
        self.check("remove", timeout)
        self.removal = (request, generation, request_id)
        return self.deleted


class MediaFixture:
    def setUp(self):
        super().setUp()
        self.grant = Mandate(uuid4(), uuid4(), 11)
        self.allowed = True
        self.store = TestStorage()
        self.show = self.make(ShowDraft("show", "Show", "en"))
        self.target = Target.of(self.show)

    def editor(self):
        if not self.allowed:
            raise PermissionDenied
        return self.grant

    def make(self, draft):
        return create_platform(self.editor, draft, key=uuid4())

    def reserve(self, spec=AUDIO, key=None):
        return reserve(self.editor, self.target, spec, key=key or uuid4(), store=self.store)

    def issue(self, item):
        return issue(self.editor, self.target, item.pk, self.store)

    def finish(self, item):
        return finalise(self.editor, self.target, item.pk, self.store)

    def issued(self, spec=AUDIO):
        item = self.reserve(spec)
        self.issue(item)
        item.refresh_from_db()
        request = ticket(item.version)
        media = {
            "audio/mpeg": Format("mp3", "mp3", 128, 44100, 1250),
            "video/mp4": Format("mp4", "h264", duration_ms=5000, width=640, height=480),
            "image/png": Format("png", width=400, height=400),
        }[spec.content_type]
        self.store.answer = Evidence(
            request.ref, request.resource, "generation-1", uuid4(), timezone.now(),
            spec.sha256, spec.size, spec.content_type, True, True, media
        )
        return item


class IngressTests(MediaFixture, TransactionTestCase):
    def test_idempotency_scope_and_ephemeral_transfer(self):
        key = uuid4()
        item = self.reserve(key=key)
        self.assertEqual(self.reserve(key=key).pk, item.pk)
        with self.assertRaisesRegex(Conflict, "retry_conflict"):
            self.reserve(replace(AUDIO, size=99), key)
        direct = self.issue(item)
        self.assertEqual((direct.expires_at, direct.method), (item.expires_at, "PUT"))
        self.assertNotIn("one-use", repr(direct))
        self.assertIsNone(self.issue(item))
        self.assertEqual(self.store.operations, ["issue"])
        self.assertEqual(self.finish(item).state, State.ISSUED)
        self.assertFalse(Registration.objects.exists())
        self.allowed = False
        with self.assertRaises(PermissionDenied):
            self.reserve(key=key)

    def test_missing_or_revoked_authority_blocks_registration_and_retry(self):
        item = self.issued()
        self.store.after_read = lambda: setattr(self, "allowed", False)
        with self.assertRaises(PermissionDenied):
            self.finish(item)
        self.assertFalse(Registration.objects.exists())
        self.allowed = True
        self.store.after_read = None
        self.store.failure = "inspect"
        with self.assertRaises(Unavailable):
            self.finish(item)
        self.store.failure = None
        self.assertEqual(self.finish(item).state, State.READY)
        self.assertEqual(self.finish(item).state, State.READY)
        self.assertEqual(self.store.operations.count("inspect"), 3)
        self.assertEqual(Registration.objects.count(), 1)
        self.assertEqual(MediaVariant.objects.get().sample_rate_hz, 44100)

    def test_concurrent_request_and_finalise_have_one_effect(self):
        key = uuid4()

        def request():
            return self.reserve(key=key).pk

        self.assertEqual(len(set(parallel(request, request))), 1)
        self.assertEqual(UploadIntent.objects.count(), 1)
        item = self.issued()

        def finish():
            return self.finish(item).state

        self.assertEqual(parallel(finish, finish), [State.READY, State.READY])
        self.assertEqual(Registration.objects.count(), 1)

    def test_reject_foreign_targets_and_resource_substitution(self):
        other = self.make(ShowDraft("other", "Other", "en"))
        foreign = Show.objects.create(
            ownership=Ownership.ORGANIZATION, slug="org", title="Org", language="en"
        )
        episode = self.make(EpisodeDraft(other.pk, "episode", "Episode", Visibility.PUBLIC))
        item = self.issued()
        for target in [
            Target.of(other), Target.of(foreign), replace(Target.of(episode), show_id=self.show.pk)
        ]:
            with self.assertRaises(PermissionDenied):
                finalise(self.editor, target, item.pk, self.store)
        with self.assertRaises(PermissionDenied):
            finalise(lambda: Mandate(uuid4(), uuid4(), 2), self.target, item.pk, self.store)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MediaAsset.objects.create(
                tenant_id=uuid4(), show=self.show, episode=episode, kind=Kind.AUDIO, access=Access.PUBLIC
            )
        self.store.answer = replace(self.store.answer, ref=replace(self.store.answer.ref, tenant_id=uuid4()))
        self.assertEqual(self.finish(item).state, State.QUARANTINED)

    def test_checksum_format_malware_and_foreign_object_quarantine(self):
        for change in [
            {"sha256": "b" * 64}, {"sha256": "etag"}, {"size": 101},
            {"clean": False}, {"detected_type": "video/mp4"}, {"private": False},
            {"resource": "another"}, {"media": Format("mp3", "mp3", duration_ms=0)}
        ]:
            item = self.issued()
            self.store.answer = replace(self.store.answer, **change)
            self.assertEqual(self.finish(item).state, State.QUARANTINED)
            self.assertEqual(self.finish(item).state, State.QUARANTINED)
        self.assertFalse(Registration.objects.exists())

    def test_upload_policy_and_quota(self):
        for values in [{"size": 0}, {"size": 2**32}, {"sha256": "etag"}, {"content_type": "image/png"}]:
            with self.assertRaises(ValidationError):
                self.reserve(replace(AUDIO, **values))
        for _ in range(8):
            self.reserve()
        with self.assertRaisesRegex(Conflict, "ingress_quota"):
            self.reserve()
        self.assertEqual(MediaAsset.objects.count(), 8)

    def test_storage_calls_never_join_an_outer_transaction_or_expose_bad_origin(self):
        item = self.reserve()
        with self.assertRaises(transaction.TransactionManagementError), transaction.atomic():
            self.issue(item)
        self.store.url = "https://upload.example.invalid@elsewhere.invalid/secret"
        with self.assertRaises(Unavailable):
            self.issue(item)
        item.version.refresh_from_db()
        self.assertEqual(item.version.state, State.QUARANTINED)

    def test_immutable_history_and_ready_transition(self):
        item = self.issued()
        with self.assertRaises(IntegrityError), transaction.atomic():
            AssetVersion.objects.filter(pk=item.version_id).update(state=State.READY)
        version = self.finish(item)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Registration.objects.filter(version=version).update(size=5)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MediaAsset.objects.filter(pk=version.asset_id).update(show_id=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            UploadIntent.objects.filter(pk=item.pk).update(expected_bytes=20)
