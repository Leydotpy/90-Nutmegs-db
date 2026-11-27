from .base import *  # noqa: F403

SECRET_KEY = "django-insecure-greenfield-tests-only"
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
ENABLE_LOCAL_ADMIN = True
