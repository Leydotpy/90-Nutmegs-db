"""Disposable DJ-06E profile. Product settings never import it."""

from importlib.metadata import version

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from tests.oidc_toolkit.settings import *  # noqa: F403
from tests.oidc_toolkit.settings import INSTALLED_APPS as ISSUER_APPS
from tests.oidc_toolkit.settings import MIDDLEWARE as ISSUER_MIDDLEWARE
from tests.oidc_toolkit.settings import OAUTH2_PROVIDER as ISSUER_OPTIONS

if version("django-allauth") != "65.23.1+nutmegs.1":
    raise ImproperlyConfigured(
        "DJ-06E needs the pinned qualification wheel. Run scripts/check-mfa.sh."
    )

INSTALLED_APPS = [*ISSUER_APPS, "allauth.usersessions", "allauth.mfa", "tests.mfa_sessions"]
ROOT_URLCONF = "tests.mfa_sessions.urls"
MIDDLEWARE = list(ISSUER_MIDDLEWARE)
MIDDLEWARE.insert(
    MIDDLEWARE.index("allauth.account.middleware.AccountMiddleware") + 1,
    "tests.mfa_sessions.sessions.CentralSessions",
)
OAUTH2_PROVIDER = {
    **ISSUER_OPTIONS,
    "OAUTH2_VALIDATOR_CLASS": "tests.mfa_sessions.grants.DeviceValidator",
}
ACCOUNT_REAUTHENTICATION_METHODS = {"password", "mfa"}
MFA_ADAPTER = "tests.mfa_sessions.sessions.FactorAdapter"
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes", "webauthn"]
MFA_RECOVERY_CODES_SHOW_ONCE = True
MFA_RECOVERY_CODE_DIGITS = 21
MFA_WEBAUTHN_USER_VERIFICATION = "required"
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_TRUST_ENABLED = False
MFA_RATE_LIMITS = {"webauthn_login": "10/m/ip"}
QUALIFICATION_FACTOR_KEY = Fernet.generate_key()
USERSESSIONS_ADAPTER = "tests.mfa_sessions.sessions.DeviceAdapter"
SESSION_COOKIE_NAME = "__Host-nutmegs-session"
CSRF_COOKIE_NAME = "__Host-nutmegs-csrf"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
