from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from api.v1.media import upload
from domains.content.commands import EpisodeDraft, Mandate, ShowDraft
from domains.content.models import Ownership, Show, Visibility
from domains.content.services import Target, archive, create_platform, release
from domains.media.delivery import PublicCopy, protected_url, public_url, select
from domains.media.intents import reserve, ticket
from domains.media.lifecycle import cleanup, maintain, reconcile, withdraw
from domains.media.models import (
    Access,
    AssetVersion,
    Kind,
    MediaAsset,
    MediaVariant,
    Product,
    Registration,
    Removal,
    Role,
    State,
    UploadIntent,
)
from domains.media.ports import (
    Allocation,
    Conflict,
    Evidence,
    Format,
    Transfer,
    Unavailable,
    Upload,
)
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
        method = {Product.OBJECT: "PUT", Product.IMAGE: "POST", Product.VIDEO: "TUS"}[
            request.product
        ]
        return Allocation(
            request.ref,
            request.resource or self.resource,
            Transfer(request.id, method, request.expires_at, self.url),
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
            request.ref,
            request.resource,
            "generation-1",
            uuid4(),
            timezone.now(),
            spec.sha256,
            spec.size,
            spec.content_type,
            True,
            True,
            media,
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
            Target.of(other),
            Target.of(foreign),
            replace(Target.of(episode), show_id=self.show.pk),
        ]:
            with self.assertRaises(PermissionDenied):
                finalise(self.editor, target, item.pk, self.store)
        with self.assertRaises(PermissionDenied):
            finalise(lambda: Mandate(uuid4(), uuid4(), 2), self.target, item.pk, self.store)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MediaAsset.objects.create(
                tenant_id=uuid4(),
                show=self.show,
                episode=episode,
                kind=Kind.AUDIO,
                access=Access.PUBLIC,
            )
        self.store.answer = replace(
            self.store.answer, ref=replace(self.store.answer.ref, tenant_id=uuid4())
        )
        self.assertEqual(self.finish(item).state, State.QUARANTINED)

    def test_checksum_format_malware_and_foreign_object_quarantine(self):
        for change in [
            {"sha256": "b" * 64},
            {"sha256": "etag"},
            {"size": 101},
            {"clean": False},
            {"detected_type": "video/mp4"},
            {"private": False},
            {"resource": "another"},
            {"media": Format("mp3", "mp3", duration_ms=0)},
        ]:
            item = self.issued()
            self.store.answer = replace(self.store.answer, **change)
            self.assertEqual(self.finish(item).state, State.QUARANTINED)
            self.assertEqual(self.finish(item).state, State.QUARANTINED)
        self.assertFalse(Registration.objects.exists())

    def test_upload_policy_and_quota(self):
        for values in [
            {"size": 0},
            {"size": 2**32},
            {"sha256": "etag"},
            {"content_type": "image/png"},
        ]:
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

    def test_reused_managed_id_or_byte_evidence_cannot_register_a_second_asset(self):
        first = self.issued(ART)
        evidence_id = self.store.answer.evidence_id
        self.finish(first)
        second = self.reserve(ART)
        with self.assertRaises(Unavailable):
            self.issue(second)
        second.version.refresh_from_db()
        self.assertEqual(second.version.state, State.QUARANTINED)
        third = self.issued()
        self.store.answer = replace(self.store.answer, evidence_id=evidence_id)
        self.assertEqual(self.finish(third).state, State.QUARANTINED)
        self.assertEqual(Registration.objects.count(), 1)

    def test_parent_withdrawal_during_inspection_blocks_derivative(self):
        source = self.finish(self.issued())
        item = self.issued(replace(AUDIO, role=Role.PREVIEW, source_id=source.pk))
        self.store.after_read = lambda: withdraw(self.editor, self.target, source.pk)
        self.assertEqual(self.finish(item).state, State.QUARANTINED)
        self.assertEqual(Registration.objects.count(), 1)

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


class LifecycleTests(MediaFixture, TransactionTestCase):
    def test_grant_is_transient_scoped_and_half_open(self):
        item = self.reserve()
        direct = self.issue(item)
        response = upload(item, direct)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.data["transfer"]["method"], "PUT")
        self.assertNotIn("resource", response.data)
        with self.assertRaises(PermissionDenied):
            upload(self.reserve(), direct)
        with patch("django.utils.timezone.now", return_value=item.expires_at):
            with self.assertRaises(PermissionDenied):
                upload(item, direct)
            self.assertEqual(self.finish(item).state, State.EXPIRED)
        self.assertFalse(Registration.objects.exists())
        self.assertEqual(Removal.objects.count(), 1)

    def test_ambiguous_allocation_cannot_create_again(self):
        item = self.reserve(ART)
        self.store.failure = "issue"
        with self.assertRaises(Unavailable):
            self.issue(item)
        with self.assertRaisesRegex(Conflict, "reconcile_first"):
            self.issue(item)
        self.store.failure = None
        result = reconcile(self.editor, self.target, item.pk, self.store)
        self.assertEqual(result.state, State.ISSUED)
        self.assertEqual(result.location.resource, self.store.resource)
        self.assertEqual(self.store.operations, ["issue", "locate", "inspect"])

    def test_replacement_and_derivative_lineage(self):
        source = self.finish(self.issued())
        derivative = replace(AUDIO, role=Role.PREVIEW, source_id=source.pk)
        with self.assertRaises(PermissionDenied):
            self.reserve(replace(derivative, access=Access.PUBLIC))
        child = self.finish(self.issued(derivative))
        self.assertEqual(child.asset.source, source)
        changed = replace(AUDIO, replace_id=source.asset_id, expected_revision=1, sha256="e" * 64)
        second = self.finish(self.issued(changed))
        self.assertEqual((second.asset_id, second.revision), (source.asset_id, 2))
        self.assertNotEqual(source.location.pk, second.location.pk)
        self.assertEqual(source.registration.sha256, AUDIO.sha256)
        with self.assertRaisesRegex(Conflict, "stale_revision"):
            self.reserve(changed)
        self.target = Target.of(self.make(ShowDraft("away", "Away", "en")))
        with self.assertRaises(PermissionDenied):
            self.reserve(derivative)

    def test_no_protected_signing_or_implicit_publication(self):
        self.finish(self.issued(ART))
        with self.assertRaises(PermissionDenied):
            public_url(self.show.pk, None, Role.ARTWORK, object())
        self.show = release(self.editor, self.target, rights_ticket=uuid4())
        self.target = Target.of(self.show)
        private = self.finish(self.issued())
        for action in ("preview", "stream", "range", "download", "hls", "segment", "image"):
            with self.assertRaises(PermissionDenied):
                protected_url(private.pk, action)
        self.assertIsNone(select(self.show.pk, None, Role.MASTER))
        with self.assertNumQueries(2):
            selected = select(self.show.pk, None, Role.ARTWORK)
        self.assertIsNotNone(selected)

        class Edge:
            origin = "media.example.invalid"
            url = "https://media.example.invalid/v/artwork"
            withdraw = None

            def resolve(self, variant, *, timeout):
                if self.withdraw:
                    self.withdraw()
                return PublicCopy(variant, self.url)

        edge = Edge()
        self.assertEqual(public_url(self.show.pk, None, Role.ARTWORK, edge), edge.url)
        edge.url = "https://public.r2.dev/v/artwork"
        edge.origin = "public.r2.dev"
        with self.assertRaises(PermissionDenied):
            public_url(self.show.pk, None, Role.ARTWORK, edge)
        edge = Edge()
        edge.withdraw = lambda: archive(self.editor, self.target)
        with self.assertRaises(PermissionDenied):
            public_url(self.show.pk, None, Role.ARTWORK, edge)
        archived = Target.of(Show.objects.get())
        self.assertEqual(withdraw(self.editor, archived, private.pk).state, State.WITHDRAWN)

    def test_withdrawing_a_replacement_does_not_republish_an_old_revision(self):
        self.show = release(self.editor, self.target, rights_ticket=uuid4())
        self.target = Target.of(self.show)
        first = self.finish(self.issued(ART))
        self.store.resource = "next-image"
        replacement = replace(ART, replace_id=first.asset_id, expected_revision=1)
        second = self.finish(self.issued(replacement))
        self.assertEqual(select(self.show.pk, None, Role.ARTWORK).ref.revision, 2)
        withdraw(self.editor, self.target, second.pk)
        self.assertIsNone(select(self.show.pk, None, Role.ARTWORK))

    def test_withdrawal_grace_hold_retry_and_verified_deletion(self):
        old = timezone.now() - timedelta(days=3)
        with patch("django.utils.timezone.now", return_value=old):
            result = self.finish(self.issued())
            row = withdraw(self.editor, self.target, result.pk)
            removal = row.removal
            self.assertFalse(cleanup(self.store, removal.pk))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Removal.objects.filter(pk=removal.pk).update(not_before=old)
        AssetVersion.objects.filter(pk=row.pk).update(hold=True)
        self.assertFalse(cleanup(self.store, removal.pk))
        AssetVersion.objects.filter(pk=row.pk).update(hold=False)
        self.assertFalse(cleanup(self.store, removal.pk))
        self.assertFalse(cleanup(self.store, removal.pk))
        self.assertEqual(self.store.operations.count("remove"), 1)
        self.store.deleted = True
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=1)):
            self.assertTrue(cleanup(self.store, removal.pk))
        self.assertTrue(cleanup(self.store, removal.pk))
        self.assertEqual(self.store.operations.count("remove"), 2)
        self.assertEqual(self.store.removal, (ticket(result), "generation-1", removal.pk))
        result.refresh_from_db()
        self.assertEqual(result.state, State.DELETED)
        self.assertIsNotNone(result.removal.confirmed_at)

    def test_incomplete_ingress_cleanup_and_source_hold_for_child(self):
        old = timezone.now() - timedelta(days=4)
        with patch("django.utils.timezone.now", return_value=old):
            item = self.reserve()
            parent = self.finish(self.issued())
            self.finish(self.issued(replace(AUDIO, role=Role.RENDITION, source_id=parent.pk)))
            removed = withdraw(self.editor, self.target, parent.pk)
        self.store.deleted = True
        self.assertFalse(cleanup(self.store, removed.removal.pk))
        with patch("django.utils.timezone.now", return_value=old + timedelta(hours=1)):
            self.assertEqual(maintain(self.store), (1, 0))
        self.assertEqual(maintain(self.store), (0, 1))
        self.assertEqual(maintain(self.store), (0, 0))
        item.version.refresh_from_db()
        self.assertEqual(item.version.state, State.DELETED)


class MediaSchemaTests(TransactionTestCase):
    def test_empty_round_trip_and_populated_refusal(self):
        def migrate(target):
            MigrationExecutor(connection).migrate([("media", target)])

        tip = "0003_retention"
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        migrate(None)
        self.assertNotIn(MediaAsset._meta.db_table, connection.introspection.table_names())
        migrate(tip)
        show = Show.objects.create(
            ownership=Ownership.PLATFORM, slug="test", title="Test", language="en"
        )
        item = MediaAsset.objects.create(
            tenant_id=uuid4(), show=show, kind=Kind.AUDIO, access=Access.PRIVATE
        )
        with self.assertRaisesRegex(DatabaseError, "Preserve populated media"):
            migrate(None)
        self.assertTrue(MediaAsset.objects.filter(pk=item.pk).exists())
        self.assertIn(("media", tip), MigrationExecutor(connection).loader.applied_migrations)
