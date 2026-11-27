import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} is required")
    return value


SECRET_KEY = required("GREENFIELD_SECRET_KEY")
if SECRET_KEY.startswith("django-insecure-") or len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("GREENFIELD_SECRET_KEY requires a strong deployment key")
ALLOWED_HOSTS = [
    host.strip() for host in required("GREENFIELD_ALLOWED_HOSTS").split(",") if host.strip()
]
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("GREENFIELD_ALLOWED_HOSTS requires named hosts")
for name in (
    "GREENFIELD_DB_NAME",
    "GREENFIELD_DB_USER",
    "GREENFIELD_DB_PASSWORD",
    "GREENFIELD_DB_HOST",
    "GREENFIELD_DB_PORT",
):
    required(name)

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
# Probes carry no credentials and are used by the container's private HTTP health checker.
SECURE_REDIRECT_EXEMPT = [r"^health/(live|ready)/$"]
