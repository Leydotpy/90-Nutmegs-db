from secrets import token_urlsafe

from config.environment import cache_config

from .base import *  # noqa: F403

SECRET_KEY = token_urlsafe(64)
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

CACHES = cache_config(secure=False)

TEST_RUNNER = "tests.runner.PostgreSQLRunner"
