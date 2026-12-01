"""Dedicated event processes use their own DB role and per-route broker credentials."""

from secrets import token_urlsafe

from config.environment import database

from .base import *  # noqa: F403

DATABASES = database(secure=True)
SECRET_KEY = token_urlsafe(64)
