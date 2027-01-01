from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import serializers

from api.v1 import commerce
from domains.commerce import memberships
from domains.commerce.memberships import apply_period
from domains.commerce.models import Action
from domains.content.services import Target
from domains.creators import editorial
from domains.media.delivery import Signed
from domains.media.lifecycle import withdraw
from domains.media.models import Access, MediaAudit, Role
from domains.media.ports import Unavailable
from domains.media.services import finalise
from nutmegs.contracts.v1 import services_pb2 as wire
from tests.test_access import AccessFixture
from tests.test_media import AUDIO, MediaFixture


class Edge:
    origin = "delivery.example.invalid"

    def __init__(self):
        self.calls = []
        self.after = None
        self.transform = None

    def sign(self, request, *, timeout):
        if connection.in_atomic_block or not 0 < timeout <= 2:
            raise AssertionError("Remote signing inside a transaction or without a deadline")
        command = request.command()
        if (
            command.capability.operation != wire.STORAGE_DELIVER
            or command.storage.object != request.ref.message()
        ):
            raise AssertionError("Unexpected v1 operation or object")
        self.calls.append(request)
        if self.after:
            self.after()
        url = f"https://{self.origin}/v1/{request.variant}/{request.permit.action}?token={uuid4().hex}"
        signed = Signed(request, url)
        return self.transform(signed) if self.transform else signed


class DeliveryTests(AccessFixture):
    def setUp(self):
        super().setUp()
        self.edge = Edge()
        self.premium = replace(AUDIO, access=Access.PREMIUM)
        self.item = self.publish(self.draft(preview_ms=500), self.premium)
        self.track = self.derive()
        self.body = {"version": str(self.track.id), "action": "stream"}

    def derive(self, *, source=None, role=Role.RENDITION, duration=1250):
        original = source or self.master
        spec = replace(
            self.premium,
            source_id=original.pk,
            role=role,
            sha256="c" * 64,
            access=original.asset.access,
        )
        self.editor = editorial.media_editor(self.owner, self.tenant, self.channel.pk)
        self.target = Target.of(self.item)
        self.store.resource = "asset-" + uuid4().hex
        intent = MediaFixture.issued(self, spec)
        facts = self.store.answer
        self.store.answer = replace(facts, media=replace(facts.media, duration_ms=duration))
        return finalise(self.editor, self.target, intent.pk, self.store)

    def deliver(self, **fields):
        return commerce.delivery(
            self.listener, self.resource(self.item), {**self.body, **fields}, edge=self.edge
        )

    def test_sign_after_policy_expires_at_shortest_grant_and_records_no_url(self):
        end = self.now + timedelta(seconds=35)
        evidence = apply_period(self.period(end=end))
        result = self.deliver()
        self.assertEqual(result["expires_at"], end)
        self.assertEqual(result["headers"]["Cache-Control"], "private, no-store")
        request = self.edge.calls[0]
        self.assertEqual(request.permit.basis, evidence.id)
        self.assertEqual(request.command().storage.use, wire.READ_STREAM)
        self.assertEqual(request.command().request_id, str(request.request_id))
        self.assertEqual(request.command().storage.grant_until.ToDatetime(tzinfo=end.tzinfo), end)
        self.assertEqual(request.ref.asset_id, self.track.asset_id)
        self.assertEqual(request.permit.tenant, self.tenant)
        self.assertEqual(request.permit.actor, self.buyer)
        self.assertEqual(request.permit.audience, self.listener.audience)
        self.assertNotIn(result["url"], repr(Signed(request, result["url"])))
        self.assertEqual(
            MediaAudit.objects.filter(action="delivery.stream", version=self.track).count(), 1
        )

    def test_no_edge_no_grant_no_wrong_action_or_mass_assignment(self):
        with self.assertRaises(PermissionDenied):
            self.deliver()
        apply_period(self.period())
        with self.assertRaises(PermissionDenied):
            commerce.delivery(self.listener, self.resource(self.item), self.body)
        for action in (
            "download",
            "preview",
            "ad_free",
            "view_video",
            "programme",
            "clip",
            "image",
            "range",
            "hls",
            "segment",
            "key",
            "invalid",
        ):
            with self.assertRaises(PermissionDenied):
                self.deliver(action=action)
        for extra in ("plan", "user", "is_staff", "tenant", "allowed", "expires_at"):
            with self.assertRaises(serializers.ValidationError):
                self.deliver(**{extra: True})
        self.assertEqual(self.edge.calls, [])

    def test_download_requires_device_and_distinct_action(self):
        plan = self.offer("offline", Action.DOWNLOAD)
        self.subscribe(plan)
        with self.assertRaises(PermissionDenied):
            self.deliver(action="download")
        with self.assertRaises(PermissionDenied):
            self.deliver()
        gate = self.permit(self.item, Action.DOWNLOAD)
        commerce.delivery(
            self.listener,
            self.resource(self.item),
            dict(self.body, action="download"),
            gate=gate,
            edge=self.edge,
        )
        self.assertEqual(self.edge.calls[0].permit.device, gate.target)
        self.assertEqual(self.edge.calls[0].command().storage.use, wire.READ_DOWNLOAD)

    def test_preview_is_separate_short_verified_asset_only(self):
        short = self.derive(role=Role.PREVIEW, duration=500)
        long = self.derive(role=Role.PREVIEW, duration=501)
        for version in (self.track, self.master, long):
            with self.assertRaises(PermissionDenied):
                self.deliver(version=str(version.id), action="preview")
        payload = {"action": "preview", "version": str(short.id)}
        result = commerce.delivery(None, self.resource(self.item), payload, edge=self.edge)
        self.assertLessEqual(result["expires_at"], timezone.now() + timedelta(seconds=60))
        self.assertIsNone(self.edge.calls[0].permit.actor)
        self.assertEqual(self.edge.calls[0].command().storage.use, wire.READ_PREVIEW)
        apply_period(self.period())
        with self.assertRaises(PermissionDenied):
            self.deliver(version=str(short.id))

    def test_no_master_alternate_original_or_cross_tenant(self):
        apply_period(self.period())
        other = self.upload(self.item, self.premium)
        track = self.derive(source=other)
        for obj in (other, self.master, track):
            with self.assertRaises(PermissionDenied):
                self.deliver(version=str(obj.pk))
        with self.assertRaises(PermissionDenied):
            commerce.delivery(
                self.listener,
                replace(self.resource(self.item), tenant=self.away.pk),
                self.body,
                edge=self.edge,
            )
        self.assertEqual(self.edge.calls, [])

    def test_revocation_while_signing_discards_result(self):
        grant = memberships.grant(self.admin, self.award(self.item), key=uuid4())
        self.edge.after = lambda: memberships.revoke(
            self.admin, self.channel.id, grant.pk, "refund", key=uuid4()
        )
        with self.assertRaises(PermissionDenied):
            self.deliver()
        self.assertEqual(len(self.edge.calls), 1)
        self.assertFalse(MediaAudit.objects.filter(action="delivery.stream").exists())
        with self.assertRaises(PermissionDenied):
            self.deliver()
        self.assertEqual(len(self.edge.calls), 1)

    def test_asset_withdrawal_while_signing_discards_result(self):
        apply_period(self.period())
        self.edge.after = lambda: withdraw(self.editor, self.target, self.track.pk)
        with self.assertRaises(PermissionDenied):
            self.deliver()
        self.assertEqual(len(self.edge.calls), 1)

    def test_wrong_binding_expiry_and_edge_failure(self):
        apply_period(self.period())
        for change in (
            lambda s: replace(s, url=s.url.replace("delivery.", "other.")),
            lambda s: replace(s, url=s.url.replace("/stream", "/download")),
            lambda s: replace(s, request=replace(s.request, expires_at=self.end)),
            lambda s: replace(s, request=replace(s.request, variant=uuid4())),
            lambda s: replace(s, url=s.url.split("?")[0]),
        ):
            self.edge.transform = change
            with self.assertRaises(PermissionDenied):
                self.deliver()

        def fail():
            raise TimeoutError

        self.edge.after = fail
        with self.assertRaises(Unavailable):
            self.deliver()

    def test_private_access_projection_and_bounded_membership_pages(self):
        first = self.period()
        apply_period(first)
        apply_period(self.period())
        apply_period(self.period(user=self.owner.subject))
        with CaptureQueriesContext(connection) as captured:
            page = commerce.memberships(self.listener, limit=1)
        self.assertLessEqual(len(captured), 5)
        second = commerce.memberships(self.listener, after=page["after"], limit=1)
        self.assertIsNone(second["after"])
        self.assertNotEqual(page["results"][0]["id"], second["results"][0]["id"])
        self.assertNotIn(str(first.source), str(page))
        result = commerce.access(self.listener, self.resource(self.item), Action.STREAM)
        self.assertEqual(set(result), {"allowed", "reason", "required_plan", "preview_allowed"})
        self.assertTrue(result["allowed"])
        with self.assertRaises(serializers.ValidationError):
            commerce.memberships(self.listener, limit=51)

    def test_ad_free_variant_cannot_use_a_standard_stream_grant(self):
        self.item = self.publish(self.draft("adfree"), replace(AUDIO, access=Access.AD_FREE))
        cut = self.derive()
        self.body["version"] = str(cut.pk)
        apply_period(self.period())
        with self.assertRaises(PermissionDenied):
            self.deliver()
        with self.assertRaises(PermissionDenied):
            self.deliver(action="ad_free")
        memberships.grant(self.admin, self.award(self.item, Action.AD_FREE), key=uuid4())
        self.assertIn("/ad_free?", self.deliver(action="ad_free")["url"])
        self.assertEqual(len(self.edge.calls), 1)

    def test_expired_listener_proof_after_signing_is_not_returned(self):
        apply_period(self.period())

        def logout():
            self.token = None

        self.edge.after = logout
        with self.assertRaises(PermissionDenied):
            self.deliver()
        self.assertFalse(MediaAudit.objects.filter(action="delivery.stream").exists())
