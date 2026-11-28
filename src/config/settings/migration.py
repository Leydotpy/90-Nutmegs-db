"""The one-off DDL process has only its own database credentials."""

from secrets import token_urlsafe

from config.environment import database

from .base import *  # noqa: F403

DATABASES = database(secure=True, migration=True)
SECRET_KEY = token_urlsafe(64)
