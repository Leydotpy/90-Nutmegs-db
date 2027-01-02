from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import yaml
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import Resolver404, resolve
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.validation import validate_schema
from rest_framework.test import APIRequestFactory

from config.transcripts import studio_editor
from domains.commerce import memberships
from domains.commerce.models import Action
from domains.content.services import Target
from domains.media.lifecycle import withdraw
from domains.playback.authority import Player
from domains.transcripts import editorial, selectors
from domains.transcripts.models import Revision
from tests.test_access import AccessFixture
from tests.test_transcripts import CONTENT

PROFILE = "api.v1.transcripts"


class TranscriptContractTests(SimpleTestCase):
    def test_isolated_openapi(self):
        schema = SchemaGenerator(urlconf=PROFILE).get_schema(public=True)
        validate_schema(schema)
        path = Path(settings.BASE_DIR).parent / "contracts" / "transcripts" / "v1" / "openapi.yaml"
        self.assertEqual(schema, yaml.safe_load(path.read_text()))
        self.assertEqual(len(schema["paths"]), 5)
        for methods in schema["paths"].values():
            self.assertEqual(list(methods), ["get"])
            self.assertEqual(methods["get"]["security"], [{"listener": []}])
        with self.assertRaises(Resolver404):
            resolve(f"/api/v1/episodes/{uuid4()}/text/transcript/en/segments/")


class TranscriptAPITests(AccessFixture):
    def setUp(self):
        super().setUp()
        self.item = self.publish(self.draft())
        self.target = Target.of(self.item)
        self.writer = studio_editor(self.owner, self.tenant)
        self.approver = studio_editor(self.publisher, self.tenant)
        self.base = f"/api/v1/episodes/{self.item.pk}/text/"
        self.route = "transcript/en-NG/"
        self.player = Player(self.listener, uuid4())

    def write(self, *, body=CONTENT, tag="en-NG", expected=0, **kwargs):
        return editorial.draft(
            self.writer,
            self.target,
            self.master.pk,
            expected=expected,
            tag=tag,
            body=body,
            **kwargs,
        )

    def approve_row(self, row):
        return editorial.decide(
            self.approver, self.target, self.master.pk, row.pk, expected=row.number, approve=True
        )

    def allow(self):
        return memberships.grant(self.admin, self.award(self.item, Action.TRANSCRIPT), key=uuid4())

    def get(self, suffix="segments/", *, prefix=None, player=True, accept="*/*", params=None):
        url = self.base + (self.route if prefix is None else prefix) + suffix
        request = APIRequestFactory().get(url, params, HTTP_ACCEPT=accept)
        if player:
            request.playback_principal = self.player
        match = resolve(request.path, urlconf=PROFILE)
        response = match.func(request, **match.kwargs)
        if hasattr(response, "render"):
            response.render()
        self.assertEqual(response["Cache-Control"], "private, no-store")
        return response

    def test_premium_requires_separate_transcript_right_on_every_read(self):
        row = self.write()
        self.assertEqual(self.get(player=False).status_code, 401)
        self.assertEqual(self.get().status_code, 404)
        memberships.grant(self.admin, self.award(self.item, Action.STREAM), key=uuid4())
        self.assertTrue(self.access(self.item).allowed)
        self.approve_row(row)
        self.assertEqual(self.get().status_code, 404)
        award = self.allow()
        self.assertEqual(self.get().status_code, 200)
        memberships.revoke(self.admin, self.channel.pk, award.pk, "chargeback", key=uuid4())
        for suffix in ("segments/", "chapters/", "captions.vtt/", "captions.srt/"):
            denied = self.get(suffix)
            self.assertEqual(denied.status_code, 404)
            self.assertNotIn(b"Kick-off", denied.content)
            self.assertNotIn(str(self.master.pk).encode(), denied.content)
        self.assertTrue(self.access(self.item).allowed)

    def test_draft_invisible_even_with_a_transcript_entitlement(self):
        self.allow()
        self.write()
        self.assertEqual(self.get().status_code, 404)
        self.assertEqual(self.get("captions.vtt/").status_code, 404)

    def test_accessible_timing_seek_search_captions_and_no_metadata_leak(self):
        self.allow()
        row = self.write()
        self.approve_row(row)
        with CaptureQueriesContext(connection) as queries:
            response = self.get(params={"page_size": 1})
        self.assertLessEqual(len(queries), 20)
        self.assertEqual(response.data["language"], "en-NG")
        self.assertEqual(response.data["revision"], str(row.pk))
        self.assertTrue(response.data["captions"])
        first = response.data["results"][0]
        self.assertEqual((first["speaker"], first["start_ms"], first["end_ms"]), ("Adé", 0, 400))
        self.assertNotIn(str(row.author), str(response.data))
        cursor = response.data["next_cursor"]
        tail = self.get(params={"cursor": cursor})
        self.assertEqual(tail.data["results"][0]["start_ms"], 401)
        self.assertIsNone(tail.data["next_cursor"])
        search = self.get(params={"q": "goal"})
        self.assertEqual(search.data["results"], tail.data["results"])
        for params in (
            {"cursor": cursor + "x"},
            {"cursor": cursor, "q": "team"},
            {"page_size": 101},
            {"user": "other"},
        ):
            self.assertEqual(self.get(params=params).status_code, 400)
        self.assertEqual(self.get("chapters/").data["results"][1]["title"], "Match")
        vtt = self.get("captions.vtt/", accept="text/vtt")
        self.assertEqual(vtt["Content-Language"], "en-NG")
        self.assertTrue(vtt.content.startswith(b"WEBVTT\n\n"))
        self.assertIn("<v Adé>Kick-off &amp; &lt;team&gt;</v>", vtt.content.decode())
        self.assertIn(b"00:00:00.401 --> 00:00:01.250", vtt.content)
        srt = self.get("captions.srt/", accept="application/x-subrip")
        self.assertIn("00:00:00,000 --> 00:00:00,400\nAdé: ", srt.content.decode())
        self.assertEqual(srt["X-Content-Type-Options"], "nosniff")
        replacement = self.write(expected=2, previous=row.pk, body=CONTENT | {"captions": False})
        self.approve_row(replacement)
        self.assertEqual(self.get(params={"cursor": cursor}).status_code, 409)
        self.assertEqual(self.get("captions.vtt/").status_code, 404)

    def test_approved_translation_and_summary_disappear_after_withdrawal(self):
        self.allow()
        main = self.write()
        self.approve_row(main)
        translated = self.write(expected=2, track="translation", tag="yo", canonical=main.pk)
        self.approve_row(translated)
        summary = self.write(
            expected=4, track="summary", canonical=main.pk, body={"summary": "Match."}
        )
        self.approve_row(summary)
        self.assertEqual(self.get(prefix="translation/yo/").data["canonical"], str(main.pk))
        self.assertEqual(self.get("summary/en-NG/", prefix="").data["summary"], "Match.")
        editorial.withdraw(self.approver, self.target, self.master.pk, main.pk, expected=6)
        self.assertEqual(self.get(prefix="translation/yo/").status_code, 404)
        self.assertEqual(self.get("summary/en-NG/", prefix="").status_code, 404)
        self.assertEqual(self.get().status_code, 404)

    def test_cross_tenant_grant_loss_and_foreign_master_are_denied(self):
        for binding in [
            studio_editor(self.other, self.away),
            studio_editor(self.other, self.tenant),
            self.approver,
        ]:
            with self.assertRaises(PermissionDenied):
                editorial.draft(
                    binding, self.target, self.master.pk, expected=0, tag="en", body=CONTENT
                )
        other = self.upload(self.item)
        with self.assertRaises(PermissionDenied):
            editorial.draft(self.writer, self.target, other.pk, expected=0, tag="en", body=CONTENT)
        row = self.write()
        self.proofs.pop(self.publisher.grant_id)
        with self.assertRaises(PermissionDenied):
            self.approve_row(row)
        self.assertEqual(Revision.objects.get().status, "draft")

    def test_source_withdrawal_and_expired_scope_fail_closed(self):
        self.allow()
        self.approve_row(self.write())
        self.assertEqual(self.get().status_code, 200)
        saved = self.token
        self.token = replace(saved, scopes=saved.scopes - {"listener.view_transcript"})
        self.assertEqual(self.get().status_code, 404)
        self.token = saved
        withdraw(self.editor, self.target, self.master.pk)
        with self.assertRaises(PermissionDenied):
            selectors.page(self.listener, self.item.pk, "transcript", "en-NG")
        self.assertEqual(self.get().status_code, 404)
