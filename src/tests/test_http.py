import json
from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase

from domains.identity.models import User


class ProbeTests(TestCase):
    def test_live_is_public_and_independent_of_database_and_credentials(self):
        with self.assertNumQueries(0):
            result = self.client.get("/health/live/", HTTP_AUTHORIZATION="Bearer irrelevant")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"status": "live"})
        self.assertEqual(result["Cache-Control"], "no-store")
        self.assertFalse(result.cookies)

    def test_ready_checks_migrated_table_even_when_empty(self):
        self.assertFalse(User.objects.exists())
        with self.assertNumQueries(1):
            result = self.client.get("/health/ready/")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"status": "ready"})

    def test_database_failure_does_not_disclose_details(self):
        with patch.object(
            User.objects, "exists", side_effect=OperationalError("private-host secret")
        ):
            result = self.client.get("/health/ready/")
            self.assertEqual(result.status_code, 503)
            self.assertEqual(result.json(), {"status": "unavailable"})
            self.assertEqual(result["Cache-Control"], "no-store")
            self.assertEqual(self.client.get("/health/live/").status_code, 200)

    def test_probes_handle_head_and_reject_writes(self):
        for url in ("/health/live/", "/health/ready/"):
            with self.subTest(url=url):
                response = self.client.head(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.content, b"")
                self.assertEqual(self.client.post(url).status_code, 405)

    def test_public_schema_matches_exposed_operational_contract(self):
        response = self.client.get(
            "/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json"
        )
        self.assertEqual(response.status_code, 200)
        schema = json.loads(response.content)
        self.assertEqual(set(schema["paths"]), {"/health/live/", "/health/ready/"})
        self.assertEqual(set(schema["paths"]["/health/ready/"]["get"]["responses"]), {"200", "503"})
