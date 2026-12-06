"""Disposable PostgreSQL qualification profile for approved ADR 0008."""

from datetime import timedelta

from config.settings.test import *  # noqa: F403
from config.settings.test import INSTALLED_APPS as PROJECT_APPS

INSTALLED_APPS = [*PROJECT_APPS, "oauth2_provider", "tests.oidc_toolkit"]
MIDDLEWARE = ["tests.oidc_toolkit.urls.CanonicalOrigin", *MIDDLEWARE]  # noqa: F405
SESSION_COOKIE_AGE = 30 * 86400
ROOT_URLCONF = "tests.oidc_toolkit.urls"
AUTH_ISSUER = "https://issuer.example.test"
ALLOWED_HOSTS = ["issuer.example.test"]
ISSUER_CLIENTS = {
    "90nutmegs-" + product: {
        "resource": AUTH_ISSUER + f"/proof/{product}/",
        "scopes": {"openid", "qualification.read", product + ".read"},
        "idle": idle,
        "absolute": absolute,
        "enabled": product != "admin",
    }
    for product, idle, absolute in (
        ("web", timedelta(days=7), timedelta(days=30)),
        ("studio", timedelta(minutes=30), timedelta(hours=12)),
        ("admin", timedelta(minutes=15), timedelta(hours=4)),
    )
}
OAUTH2_PROVIDER = {
    "OIDC_ENABLED": True,
    "OIDC_ISS_ENDPOINT": AUTH_ISSUER,
    "OIDC_RESPONSE_TYPES_SUPPORTED": ["code"],
    "OIDC_TOKEN_ENDPOINT_AUTH_METHODS_SUPPORTED": ["client_secret_basic"],
    "OIDC_RP_INITIATED_LOGOUT_ENABLED": True,
    "OIDC_RP_INITIATED_LOGOUT_STRICT_REDIRECT_URIS": True,
    "OIDC_RP_INITIATED_LOGOUT_ACCEPT_EXPIRED_TOKENS": False,
    "OIDC_JWKS_MAX_AGE_SECONDS": 30,
    "OAUTH2_VALIDATOR_CLASS": "tests.oidc_toolkit.policy.GrantValidator",
    "ALLOWED_REDIRECT_URI_SCHEMES": ["https"],
    "SCOPES": {s: s for c in ISSUER_CLIENTS.values() for s in c["scopes"]},
    "RESOURCE_SERVER_TOKEN_RESOURCE_VALIDATOR": "tests.oidc_toolkit.policy.resource_allowed",
    "DEFAULT_SCOPES": ["openid"],
    "AUTHORIZATION_CODE_EXPIRE_SECONDS": 60,
    "ACCESS_TOKEN_EXPIRE_SECONDS": 300,
    "ID_TOKEN_EXPIRE_SECONDS": 300,
    "REFRESH_TOKEN_EXPIRE_SECONDS": 30 * 86400,
    "PKCE_REQUIRED": True,
    "ROTATE_REFRESH_TOKEN": True,
    "REFRESH_TOKEN_REUSE_PROTECTION": True,
    "REFRESH_TOKEN_GRACE_PERIOD_SECONDS": 0,
    **{
        "COMPLIANT_BCP_RFC9700_" + flag: True
        for flag in (
            "IMPLICIT_GRANT",
            "PASSWORD_GRANT",
            "PKCE_METHOD",
            "ACCESS_TOKEN_TRANSPORT",
            "AUTHZ_RESPONSE_ISS",
            "TOKEN_STORAGE",
            "REFRESH_TOKEN",
            "REDIRECT_URI_SCHEME",
            "REDIRECT_URI_MATCHING",
            "PKCE_REQUIRED",
        )
    },
}
# Explicit references for Django's swappable migration dependency resolver.
OAUTH2_PROVIDER_APPLICATION_MODEL = "oauth2_provider.Application"
OAUTH2_PROVIDER_GRANT_MODEL = "oauth2_provider.Grant"

IDENTITY_REVOKE_ISSUER_GRANTS = "tests.oidc_toolkit.lifecycle.revoke_grants"
