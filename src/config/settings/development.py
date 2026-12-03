import os

from config.environment import cache_config, integer
from config.social import registrations

from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = os.environ.get("GREENFIELD_SECRET_KEY", "django-insecure-greenfield-local-only")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
ENABLE_LOCAL_ADMIN = True

CACHES = cache_config(secure=False)

if os.environ.get("GREENFIELD_DEV_SMTP_PORT"):
    EMAIL_BACKEND = "domains.identity.mail.AccountSMTPBackend"
    EMAIL_HOST = "127.0.0.1"
    EMAIL_PORT = integer("DEV_SMTP_PORT", 1025, 1, 65535)

SOCIAL_REGISTRATIONS = registrations()
