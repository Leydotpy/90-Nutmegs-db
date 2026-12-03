"""Isolated issuer qualification. Loaded only by an explicit Django test command."""

from config.settings.test import *  # noqa: F403
from config.settings.test import INSTALLED_APPS as PROJECT_APPS

INSTALLED_APPS = [*PROJECT_APPS, "allauth.idp", "allauth.idp.oidc"]
ROOT_URLCONF = "tests.oidc_candidate.urls"
AUTH_ISSUER = "https://issuer.example.test"
ALLOWED_HOSTS = ["issuer.example.test"]
IDP_OIDC_AUTH_METHODS = ["client_secret_basic"]
IDP_OIDC_INTROSPECTION_ENABLED = True
IDP_OIDC_INTROSPECTION_AUTH_METHODS = ["client_secret_basic"]
IDP_OIDC_INTROSPECTION_CROSS_CLIENT_ALLOWED = False
IDP_OIDC_DCR_ENABLED = False
IDP_OIDC_CIMD_ENABLED = False
IDP_OIDC_ACCESS_TOKEN_FORMAT = "opaque"
IDP_OIDC_SCOPE_CHOICES = ["openid", "email", "qualification.read"]
IDP_OIDC_AUTHORIZATION_CODE_EXPIRES_IN = 60
IDP_OIDC_ACCESS_TOKEN_EXPIRES_IN = 300
IDP_OIDC_ID_TOKEN_EXPIRES_IN = 300
IDP_OIDC_ROTATE_REFRESH_TOKEN = True
IDP_OIDC_REFRESH_TOKEN_EXPIRES_IN = 3600
IDP_OIDC_JWKS_CACHE_CONTROL = 30
