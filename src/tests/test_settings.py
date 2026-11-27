import os
import secrets
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class ProductionSettingsTests(SimpleTestCase):
    def test_missing_key_and_unsafe_deployment_defaults_stop_startup(self):
        runtime = {
            "GREENFIELD_SECRET_KEY": secrets.token_urlsafe(64),
            "GREENFIELD_ALLOWED_HOSTS": "api.example.org",
            "GREENFIELD_DB_NAME": "isolated",
            "GREENFIELD_DB_USER": "isolated",
            "GREENFIELD_DB_PASSWORD": "synthetic-test",
            "GREENFIELD_DB_HOST": "localhost",
            "GREENFIELD_DB_PORT": "5432",
        }
        for name, value in (
            ("GREENFIELD_SECRET_KEY", ""),
            ("GREENFIELD_SECRET_KEY", "short"),
            ("GREENFIELD_ALLOWED_HOSTS", "*"),
            ("GREENFIELD_DB_HOST", ""),
        ):
            with self.subTest(name=name, value=value):
                result = subprocess.run(
                    [sys.executable, "-c", "from config.wsgi import application"],
                    cwd=Path(settings.BASE_DIR),
                    env={
                        **os.environ,
                        **runtime,
                        name: value,
                        "DJANGO_SETTINGS_MODULE": "config.settings.production",
                    },
                    text=True,
                    capture_output=True,
                    timeout=10,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"ImproperlyConfigured: {name}", result.stderr)
                self.assertNotIn(runtime["GREENFIELD_SECRET_KEY"], result.stderr)
