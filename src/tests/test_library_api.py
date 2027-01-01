from pathlib import Path
from uuid import uuid4

import yaml
from django.conf import settings
from django.test import SimpleTestCase
from django.urls import Resolver404, resolve
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.validation import validate_schema
from rest_framework.test import APIRequestFactory

from domains.library.models import Queue
from tests.test_library import LibraryFixture

ROOT = "/api/v1/me/"
PROFILE = "api.v1.library"


class LibraryContractTests(SimpleTestCase):
    def test_schema_and_isolation(self):
        schema = SchemaGenerator(urlconf=PROFILE).get_schema(public=True)
        validate_schema(schema)
        path = Path(settings.BASE_DIR).parent / "contracts" / "library" / "v1" / "openapi.yaml"
        self.assertEqual(schema, yaml.safe_load(path.read_text()))
        self.assertEqual(len(schema["paths"]), 27)
        for path, methods in schema["paths"].items():
            for method, definition in methods.items():
                self.assertEqual(definition["security"], [{"listener": []}])
                if method != "get":
                    parameters = {p["name"] for p in definition["parameters"] if p.get("required")}
                    self.assertTrue({"If-Match", "Idempotency-Key"} <= parameters)
                    self.assertTrue(
                        {"400", "401", "404", "409", "412", "428"} <= definition["responses"].keys()
                    )
        self.assertFalse(schema["components"]["schemas"]["QueueOrder"]["additionalProperties"])
        with self.assertRaises(Resolver404):
            resolve(ROOT + "queue/")


class LibraryAPITests(LibraryFixture):
    def call(self, method, route, body=None, *, player=None, tag=None, key=None):
        factory = APIRequestFactory()
        headers = {}
        if tag is not None:
            headers["HTTP_IF_MATCH"] = tag
        if key is not None:
            headers["HTTP_IDEMPOTENCY_KEY"] = str(key)
        request = getattr(factory, method)(ROOT + route, body, format="json", **headers)
        if player is not None:
            request.playback_principal = player
        match = resolve(request.path, urlconf=PROFILE)
        response = match.func(request, **match.kwargs)
        response.render()
        self.assertEqual(response["Cache-Control"], "private, no-store")
        return response

    def write(self, route, body, *, player=None, method="post", key=None):
        actor = player or self.phone
        return self.call(
            method,
            route,
            body,
            player=actor,
            tag=self.page(player=actor).validator,
            key=key or uuid4(),
        )

    def test_untrusted_identity_and_validation(self):
        denied = self.call("get", "queue/")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(denied["WWW-Authenticate"], "Bearer")
        self.assertFalse(Queue.objects.exists())
        for body in (
            {"action": "clear", "owner": str(self.buyer)},
            {"action": "clear", "guest": str(self.binding.guest)},
            {"action": "move", "episode": str(self.first), "position": False},
            {"action": "add_last", "episode": str(uuid4())},
        ):
            response = self.write("queue/commands/", body)
            self.assertEqual(response.status_code, 404 if body["action"] == "add_last" else 400)
            self.assertNotIn(str(self.buyer), str(response.data))
            self.assertIn("request_id", response.data)
        malformed = {"name": "A", "kind": "smart", "rules": {"injection": "untrusted"}}
        self.assertEqual(self.write("playlists/create/", malformed).status_code, 400)
        self.assertEqual(self.call("get", "queue/?owner=x", player=self.phone).status_code, 400)
        for query, code in (
            ("page_size=101", "invalid_page_size"),
            ("cursor=bad", "invalid_cursor"),
        ):
            result = self.call("get", "queue/?" + query, player=self.phone)
            self.assertEqual(result.status_code, 400)
            self.assertEqual(result.data["error"]["code"], code)

    def test_preconditions_conflicts_and_reply_replay(self):
        tag = self.call("get", "queue/", player=self.phone)["ETag"]
        command = {"action": "add_last", "episode": str(self.first)}
        key = uuid4()

        def send(expected, body=command, retry=key):
            return self.call(
                "post", "queue/commands/", body, player=self.phone, key=retry, tag=expected
            )

        self.assertEqual(send(None).status_code, 428)
        self.assertEqual(send("W/" + tag).status_code, 412)
        self.assertEqual(send(tag, retry=None).status_code, 400)
        first = send(tag)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(send(tag).data, first.data)
        self.assertEqual(send(tag, {"action": "clear"}).status_code, 409)
        self.assertEqual(send(tag, retry=uuid4()).status_code, 412)
        latest = self.call("get", "queue/", player=self.tv)
        self.assertEqual(latest["ETag"], first["ETag"])
        self.assertEqual(latest.data["results"], [{"episode_id": str(self.first), "position": 0}])
        self.assertIsNone(latest.data["next_cursor"])
        self.assertFalse(self.call("get", "queue/", player=self.anonymous).data["results"])

    def test_playlist_library_detail_and_guest_privacy(self):
        folder = self.write("folders/create/", {"name": "A"}, player=self.anonymous)
        self.assertEqual(folder.status_code, 201)
        result = self.write(
            "playlists/create/",
            {"name": "B", "kind": "manual", "folder": folder.data["resource"]},
            player=self.anonymous,
        )
        self.assertEqual(result.status_code, 201)
        target = result["Location"].removeprefix(ROOT)
        self.assertEqual(self.call("get", target, player=self.phone).status_code, 404)
        self.assertEqual(self.call("get", target, player=self.anonymous).data["name"], "B")
        playlist = result.data["resource"]
        self.assertEqual(
            self.write(
                "playlists/commands/",
                {"action": "add_last", "episode": str(self.first), "playlist": playlist},
                player=self.anonymous,
            ).status_code,
            200,
        )
        listed = self.call("get", "items/?playlist=" + playlist, player=self.anonymous)
        self.assertEqual(listed.data["results"][0]["episode_id"], str(self.first))
        self.assertEqual(
            self.call("get", "items/?playlist=" + playlist, player=self.phone).status_code, 404
        )
        self.assertFalse(self.ids(self.anonymous))

    def test_follow_inbox_pin_and_bookmark_routes(self):
        route = f"follows/shows/{self.channel.pk}/"
        self.assertEqual(self.write(route, {"newest": 1}, method="put").status_code, 200)
        for collection in ("follows", "inbox", "downloads"):
            self.assertEqual(
                len(self.call("get", collection + "/", player=self.phone).data["results"]), 1
            )
        self.assertEqual(
            self.write("downloads/pin/", {"episode": str(self.first), "pinned": True}).status_code,
            200,
        )
        self.assertEqual(self.write(route, None, method="delete").status_code, 200)
        self.assertTrue(
            self.call("get", "downloads/", player=self.phone).data["results"][0]["pinned"]
        )
        result = self.write(
            "bookmarks/create/",
            {"episode": str(self.first), "position_ms": 50, "note": "owner only"},
        )
        self.assertEqual(result.status_code, 201)
        path = result["Location"].removeprefix(ROOT)
        self.assertEqual(self.call("get", path, player=self.phone).data["note"], "owner only")
        denied = self.call("get", path, player=self.other_player)
        self.assertEqual(denied.status_code, 404)
        self.assertNotIn("owner only", str(denied.data))
