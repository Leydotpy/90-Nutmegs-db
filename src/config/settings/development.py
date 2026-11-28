import os

from config.environment import cache_config

from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = os.environ.get("GREENFIELD_SECRET_KEY", "django-insecure-greenfield-local-only")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
ENABLE_LOCAL_ADMIN = True

CACHES = cache_config(secure=False)
