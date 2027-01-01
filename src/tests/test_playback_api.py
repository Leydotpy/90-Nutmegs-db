from pathlib import Path
from uuid import uuid4

import yaml
from django.conf import settings
from django.test import SimpleTestCase
from django.urls import Resolver404, resolve
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.validation import validate_schema
from rest_framework.test import APIRequestFactory

from domains.playback.models import PlaybackProgress
from tests.test_playback import PlaybackFixture

ROOT = "/api/v1/me/"
START = ROOT + "listening-sessions/"
CURRENT = START + "active/"
CONTINUE = ROOT + "continue-listening/"
PROFILE = "api.v1.playback"


class PlaybackContractTests(SimpleTestCase):
    def test_openapi_is_valid_and_routes_remain_isolated(self):
        schema = SchemaGenerator(urlconf=PROFILE).get_schema(public=True)
        validate_schema(schema)
        path = Path(settings.BASE_DIR).parent / "contracts" / "playback" / "v1" / "openapi.yaml"
        self.assertEqual(schema, yaml.safe_load(path.read_text()))
        paths = schema["paths"]
        self.assertEqual(len(paths), 6)
        update = paths[ROOT + "progress/{episode_id}/"]["patch"]
        self.assertTrue(
            next(p["required"] for p in update["parameters"] if p["name"] == "If-Match")
        )
        self.assertEqual(update["security"], [{"listener": []}])
        self.assertTrue(
            {"200", "400", "401", "404", "409", "412", "428", "429"} <= update["responses"].keys()
        )
        model = schema["components"]["schemas"]["PatchedCheckpoint"]
        self.assertEqual(set(model["required"]), {"position_ms", "event", "sequence"})
        self.assertFalse(model["additionalProperties"])
        with self.assertRaises(Resolver404):
            resolve(START)


class PlaybackAPITests(PlaybackFixture):
    def setUp(self):
        super().setUp()
        self.factory = APIRequestFactory()
        self.body = {"episode": str(self.item.pk)}
        self.update = ROOT + f"progress/{self.item.pk}/"

    def call(self, method, url, body=None, *, player=None, **headers):
        request = getattr(self.factory, method)(url, body, format="json", **headers)
        if player:
            request.playback_principal = player
        match = resolve(request.path, urlconf=PROFILE)
        response = match.func(request, **match.kwargs)
        response.render()
        self.assertEqual(response["Cache-Control"], "private, no-store")
        return response

    def create(self, player, **headers):
        return self.call(
            "post", START, self.body, player=player, HTTP_IDEMPOTENCY_KEY=str(uuid4()), **headers
        )

    def test_untrusted_headers_and_ownership_fields_never_authenticate(self):
        denied = self.call("post", START, self.body, HTTP_AUTHORIZATION="Bearer unverified")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(denied["WWW-Authenticate"], "Bearer")
        self.assertNotIn("unverified", str(denied.data))
        self.assertEqual(self.call("post", START, self.body, player=self.phone).status_code, 400)
        for key in ("user", "guest", "device", "duration_ms", "completed", "tenant"):
            body = {**self.body, key: str(uuid4())}
            response = self.call(
                "post", START, body, player=self.phone, HTTP_IDEMPOTENCY_KEY=str(uuid4())
            )
            self.assertEqual(response.status_code, 400)
        self.assertFalse(PlaybackProgress.objects.exists())

    def test_strong_validator_required_and_retry_safe(self):
        created = self.create(self.phone)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created["Location"], CURRENT)
        body = {"position_ms": 300, "sequence": 1, "event": "seek"}

        def send(**headers):
            return self.call("patch", self.update, body, player=self.phone, **headers)

        self.assertEqual(send().status_code, 428)
        self.assertEqual(send(HTTP_IF_MATCH="*").status_code, 412)
        response = send(HTTP_IF_MATCH=created["ETag"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(send(HTTP_IF_MATCH=created["ETag"]).data, response.data)
        self.assertNotEqual(response["ETag"], created["ETag"])
        body["position_ms"] = 301
        self.assertEqual(send(HTTP_IF_MATCH=created["ETag"]).status_code, 412)
        self.assertEqual(self.create(self.tv).status_code, 428)
        next_device = self.create(self.tv, HTTP_IF_MATCH=response["ETag"])
        self.assertEqual(next_device.data["position_ms"], 300)
        self.assertEqual(self.call("get", CURRENT, player=self.tv).data, next_device.data)
        page = self.call("get", CONTINUE, player=self.tv)
        self.assertEqual(page.data["results"][0]["episode"], str(self.item.pk))
        self.assertNotIn("device", page.data["results"][0])
        self.assertEqual(self.call("get", CONTINUE + "?limit=100", player=self.tv).status_code, 400)

    def test_throttle_and_invalid_wire_values(self):
        start = self.create(self.anonymous)

        def send(**edits):
            body = {"position_ms": 100, "event": "heartbeat", "sequence": 1, **edits}
            return self.call(
                "patch", self.update, body, player=self.anonymous, HTTP_IF_MATCH=start["ETag"]
            )

        first = send()
        self.assertEqual(first.status_code, 429)
        self.assertEqual(first["Retry-After"], "15")
        for invalid in (
            {"sequence": "1"},
            {"position_ms": 100.5},
            {"position_ms": True},
            {"completed": True},
            {"position_ms": 50000},
            {"event": "guess"},
        ):
            self.assertEqual(send(**invalid).status_code, 400)
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 0)

    def test_revoke_active_and_forbid_reconnect(self):
        self.assertEqual(self.call("get", CURRENT, player=self.phone).status_code, 204)
        start = self.create(self.phone)
        inventory = self.call("get", ROOT + "playback-devices/", player=self.phone)
        self.assertEqual(inventory.data[0]["id"], start.data["device"])
        self.assertNotIn("installation", inventory.data[0])
        path = ROOT + "playback-devices/" + start.data["device"] + "/"
        self.assertEqual(self.call("delete", path, player=self.phone).status_code, 204)
        self.assertEqual(self.create(self.phone).status_code, 404)
        self.assertEqual(self.call("get", CURRENT, player=self.tv).status_code, 204)
