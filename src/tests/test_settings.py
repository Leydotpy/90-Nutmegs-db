import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config import environment as env


class ProductionSettingsTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        signing = Path(cls.folder.name) / "signing.pem"
        signing.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        cls.runtime = {
            "GREENFIELD_SECRET_KEY": secrets.token_urlsafe(64),
            "GREENFIELD_ALLOWED_HOSTS": "auth.example.org,api.example.org",
            "GREENFIELD_AUTH_ISSUER": "https://auth.example.org",
            "GREENFIELD_DB_NAME": "isolated",
            "GREENFIELD_DB_USER": "isolated",
            "GREENFIELD_DB_PASSWORD": secrets.token_hex(20),
            "GREENFIELD_DB_HOST": "db",
            "GREENFIELD_DB_PORT": "5432",
            "GREENFIELD_CACHE_URL": "rediss://:fixture@cache:6379/0",
            "GREENFIELD_OIDC_SIGNING_KEY_FILE": str(signing),
            "GREENFIELD_EMAIL_HOST": "smtp.example.org",
            "GREENFIELD_EMAIL_USER": "fixture",
            "GREENFIELD_EMAIL_PASSWORD": secrets.token_hex(20),
            "GREENFIELD_EMAIL_FROM": "accounts@example.org",
        }

    def boot(self, code, **changes):
        base = {k: v for k, v in os.environ.items() if not k.startswith("GREENFIELD_")}
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=settings.BASE_DIR,
            env={
                **base,
                **self.runtime,
                "DJANGO_SETTINGS_MODULE": "config.settings.production",
                **changes,
            },
            capture_output=True,
            text=True,
            timeout=12,
        )

    def test_unsafe_deployment_stops_before_serving(self):
        for key, value in (
            ("SECRET_KEY", ""),
            ("SECRET_KEY", "short"),
            ("ALLOWED_HOSTS", ".example.org"),
            ("ALLOWED_HOSTS", "*"),
            ("DB_HOST", ""),
            ("AUTH_ISSUER", "http://auth.example.org"),
            ("AUTH_ISSUER", "https://elsewhere.example.org"),
            ("CACHE_URL", "redis://cache:6379/0"),
            ("CACHE_URL", "rediss://:secret@cache:6379/0?ssl_cert_reqs=none"),
            ("OIDC_SIGNING_KEY_FILE", "/does-not-exist"),
            ("EMAIL_PASSWORD", ""),
            ("CSRF_ORIGINS", "https://*.example.org"),
            ("CORS_ORIGINS", "https://app.example.org/path"),
            ("TRUSTED_PROXIES", "0.0.0.0/0"),
            ("DB_BUDGET", "5"),
            ("HSTS_PRELOAD", "1"),
        ):
            with self.subTest(setting=key):
                name = "GREENFIELD_" + key
                result = self.boot("from config.wsgi import application", **{name: value})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"ImproperlyConfigured: {name}", result.stderr)
                for secret in (
                    "GREENFIELD_SECRET_KEY",
                    "GREENFIELD_DB_PASSWORD",
                    "GREENFIELD_EMAIL_PASSWORD",
                ):
                    self.assertNotIn(self.runtime[secret], result.stderr)

    def test_required_service_adapters_fail_closed_in_web_and_worker(self):
        for profile in ("production", "staging"):
            for route, expected in (
                ("events", "GREENFIELD_EVENT_MODE"),
                ("storage", "No qualified"),
                ("tests.service_fakes.MemoryTransport", "unknown service port"),
                (",", "unknown service port"),
            ):
                result = self.boot(
                    "from config.wsgi import application",
                    GREENFIELD_REQUIRED_SERVICE_PORTS=route,
                    DJANGO_SETTINGS_MODULE=f"config.settings.{profile}",
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr)
        for role in ("worker", "scheduler", "check-broker"):
            result = self.boot(
                "from config.runtime import main; main()",
                GREENFIELD_IMAGE_ROLE=role,
                GREENFIELD_REQUIRED_SERVICE_PORTS="processing",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No qualified service adapter for processing", result.stderr)

    def test_event_binding_requires_named_tls_identity_and_a_registered_route(self):
        credential = secrets.token_urlsafe(24)
        config = {
            "GREENFIELD_REQUIRED_SERVICE_PORTS": "events",
            "GREENFIELD_EVENT_MODE": "consume",
            "GREENFIELD_EVENT_SUBSCRIPTION": "lifecycle",
            "GREENFIELD_EVENT_AUDIENCE": "identity.lifecycle",
            "GREENFIELD_EVENT_PRODUCER": "django.identity",
            "GREENFIELD_EVENT_TENANT": "global",
            "GREENFIELD_EVENT_CONSUME_URL": f"rediss://reader:{credential}@broker:6379/0",
        }
        command = "from config.wsgi import application"
        self.assertEqual(self.boot(command, **config).returncode, 0)
        for key, value in (
            ("GREENFIELD_EVENT_CONSUME_URL", f"redis://reader:{credential}@broker:6379/0"),
            ("GREENFIELD_EVENT_CONSUME_URL", f"rediss://default:{credential}@broker:6379/0"),
            ("GREENFIELD_EVENT_PRODUCER", "processor"),
            ("GREENFIELD_EVENT_TENANT", "00000000-0000-0000-0000-000000000001"),
        ):
            with self.subTest(key=key, value=value):
                result = self.boot(command, **(config | {key: value}))
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(credential, result.stderr)

    def test_verified_web_wiring_and_library_settings(self):
        code = """
from django.conf import settings
# Only this subprocess enables the vendor apps to inspect the adapter contract.
settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, 'allauth', 'allauth.account', 'allauth.socialaccount', 'allauth.idp', 'allauth.idp.oidc']
settings.MIDDLEWARE = [*settings.MIDDLEWARE, 'allauth.account.middleware.AccountMiddleware']
import django
django.setup()
from allauth.idp.oidc import app_settings
from allauth.idp.oidc.adapter import get_adapter
from allauth.account import app_settings as account
from django.core.mail import get_connection
from django.core.cache import cache
from django.test import Client
assert app_settings.PRIVATE_KEY == settings.IDP_OIDC_PRIVATE_KEY
assert get_adapter().get_issuer() == 'https://auth.example.org'
assert account.RATE_LIMITS['login_failed'] == '5/5m/key,10/m/ip'
mail = get_connection()
assert mail.use_tls and mail.timeout == 5 and mail.host == 'smtp.example.org'
assert settings.SESSION_COOKIE_DOMAIN is None and settings.CSRF_COOKIE_DOMAIN is None
assert settings.SESSION_COOKIE_SECURE and settings.SESSION_COOKIE_HTTPONLY
assert settings.CSRF_COOKIE_SECURE and settings.CSRF_COOKIE_HTTPONLY
assert settings.DATABASES['default']['OPTIONS']['sslmode'] == 'verify-full'
assert settings.CACHES['default']['OPTIONS']['ssl_check_hostname']
assert not settings.DEBUG
"""
        r = self.boot(code)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_file_secrets_and_bad_broker_urls_report_only_setting_names(self):
        with patch.dict(
            os.environ, {"GREENFIELD_KEY": "fixture-sensitive", "GREENFIELD_KEY_FILE": "/no-file"}
        ):
            with self.assertRaisesMessage(
                ImproperlyConfigured, "GREENFIELD_KEY must have a single secret source"
            ):
                env.secret("KEY")
        for url in (
            "redis://:fixture-sensitive@broker/0",
            "rediss://broker/0",
            "rediss://:fixture-sensitive@broker/0?ssl_cert_reqs=none",
        ):
            with patch.dict(os.environ, {"GREENFIELD_BROKER_URL": url}):
                with self.assertRaises(ImproperlyConfigured) as caught:
                    env.kv_url("BROKER_URL", True)
                self.assertNotIn("fixture-sensitive", str(caught.exception))
