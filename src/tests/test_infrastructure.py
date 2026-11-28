import io
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_network
from logging import makeLogRecord
from unittest.mock import patch
from uuid import UUID, uuid4

from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from redis.exceptions import ConnectionError as CacheConnectionError

from config import environment as env
from config.telemetry import SafeFormatter, correlation_id


class RequestTests(TestCase):
    @override_settings(
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[],
        TRUSTED_PROXY_NETWORKS=(ip_network("10.9.0.0/24"),),
    )
    def test_only_the_ingress_controls_the_forwarded_scheme_and_single_client_ip(self):
        for peer, proto, code in (
            ("10.9.0.2", "https", 200),
            ("10.8.0.2", "https", 301),
            ("10.9.0.2", "https,http", 301),
        ):
            r = self.client.get(
                "/health/live/",
                REMOTE_ADDR=peer,
                HTTP_HOST="testserver",
                HTTP_X_FORWARDED_PROTO=proto,
                HTTP_X_FORWARDED_FOR="192.0.2.4",
                HTTP_X_FORWARDED_HOST="irrelevant.example.org",
            )
            self.assertEqual(r.status_code, code)
            self.assertEqual(r.wsgi_request.get_host(), "testserver")
            self.assertEqual(
                r.wsgi_request.META["REMOTE_ADDR"], "192.0.2.4" if peer == "10.9.0.2" else peer
            )
        r = self.client.get(
            "/health/live/", REMOTE_ADDR="10.9.0.2", HTTP_X_FORWARDED_FOR="192.0.2.4, 10.9.0.3"
        )
        self.assertEqual(r.wsgi_request.META["REMOTE_ADDR"], "10.9.0.2")

    @override_settings(CORS_ALLOWED_ORIGINS=["https://studio.example.org"])
    def test_cors_requires_exact_origin_and_protects_credentials(self):
        for origin, allowed in (
            ("https://studio.example.org", True),
            ("https://other.example.org", False),
        ):
            r = self.client.options(
                "/api/v1/schema/", HTTP_ORIGIN=origin, HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET"
            )
            self.assertEqual(r.get("Access-Control-Allow-Origin"), origin if allowed else None)
            self.assertNotIn("Access-Control-Allow-Credentials", r)
        self.assertNotIn(
            "Access-Control-Allow-Origin",
            self.client.get("/health/live/", HTTP_ORIGIN="https://studio.example.org"),
        )
        self.assertNotIn(
            "Access-Control-Allow-Origin", self.client.get("/api/v1/schema/", HTTP_ORIGIN="null")
        )

    def test_request_log_contains_only_safe_correlation_and_status(self):
        rid, cid = str(uuid4()), str(uuid4())
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(SafeFormatter())
        logger = logging.getLogger("config.http")
        logger.addHandler(handler)
        try:
            r = self.client.get(
                "/health/live/?token=private-marker",
                HTTP_AUTHORIZATION="Bearer private-marker",
                HTTP_X_REQUEST_ID=rid,
                HTTP_X_CORRELATION_ID=cid,
            )
        finally:
            logger.removeHandler(handler)
        entry = json.loads(stream.getvalue())
        self.assertEqual((r["X-Request-ID"], entry["request_id"]), (rid, rid))
        self.assertEqual((r["X-Correlation-ID"], entry["correlation_id"]), (cid, cid))
        self.assertEqual((entry["event"], entry["status"]), ("http_request", 200))
        self.assertNotIn("private-marker", stream.getvalue())
        self.assertIsNone(correlation_id.get())
        bad = self.client.get("/health/live/", HTTP_X_REQUEST_ID="private-marker")
        self.assertEqual(str(UUID(bad["X-Request-ID"])), bad["X-Correlation-ID"])
        record = makeLogRecord({"msg": "sensitive %s", "args": ("private-marker",)})
        self.assertNotIn("sensitive", SafeFormatter().format(record))

    def test_cache_failure_is_critical_to_readiness_only(self):
        with patch(
            "config.dependencies.cache.set", side_effect=CacheConnectionError("private-marker")
        ):
            self.assertEqual(self.client.get("/health/live/").json(), {"status": "live"})
            r = self.client.get("/health/ready/")
            self.assertEqual((r.status_code, r.json()), (503, {"status": "unavailable"}))


class CacheAndBudgetTests(SimpleTestCase):
    def test_real_shared_cache_counts_concurrent_clients(self):
        key = f"test-rate-{uuid4()}"
        try:
            self.assertTrue(cache.add(key, 0, timeout=30))
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(
                    sorted(pool.map(lambda _: cache.incr(key), range(12))), list(range(1, 13))
                )
            self.assertEqual(cache.get(key), 12)
        finally:
            cache.delete(key)

    def test_rolling_database_budget_and_timeouts(self):
        with patch.dict(
            os.environ,
            {
                "GREENFIELD_DB_BUDGET": "12",
                "GREENFIELD_DB_POOL_SIZE": "2",
                "GREENFIELD_WEB_WORKERS": "2",
                "GREENFIELD_WEB_REPLICAS": "1",
                "GREENFIELD_DB_RESERVED": "5",
            },
        ):
            with self.assertRaisesMessage(ImproperlyConfigured, "GREENFIELD_DB_BUDGET"):
                env.database(False)
            with patch.dict(os.environ, {"GREENFIELD_DB_BUDGET": "13"}):
                self.assertIn(
                    "statement_timeout=5000", env.database(False)["default"]["OPTIONS"]["options"]
                )
                self.assertIn(
                    "statement_timeout=120000",
                    env.database(False, migration=True)["default"]["OPTIONS"]["options"],
                )


class MigrationLockTests(TestCase):
    def test_second_migrator_cannot_enter_the_same_database(self):
        from contextlib import redirect_stderr

        import psycopg
        from django.db import connection

        from config.runtime import migrate

        # The external connection owns a different PostgreSQL session.
        with psycopg.connect(**connection.get_connection_params()) as owner:
            owner.execute("SELECT pg_advisory_lock(9003, 1)")
            message = io.StringIO()
            with redirect_stderr(message):
                self.assertEqual(migrate(False), 1)
            self.assertIn("Another greenfield migration", message.getvalue())
