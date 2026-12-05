"""Opt-in DJ-06F profile. The application and predecessor profiles do not import it."""

from tests.mfa_sessions.settings import *  # noqa: F403
from tests.mfa_sessions.settings import INSTALLED_APPS as MFA_APPS
from tests.mfa_sessions.settings import ISSUER_CLIENTS as MFA_CLIENTS
from tests.mfa_sessions.settings import MIDDLEWARE as MFA_MIDDLEWARE
from tests.mfa_sessions.settings import OAUTH2_PROVIDER as MFA_OPTIONS

INSTALLED_APPS = [*MFA_APPS, "tests.bff"]
MIDDLEWARE = ["tests.bff.routes.HostRouter", *MFA_MIDDLEWARE]
ROOT_URLCONF = "tests.bff.routes"
ISSUER_CLIENTS = {
    **MFA_CLIENTS,
    "90nutmegs-admin": {**MFA_CLIENTS["90nutmegs-admin"], "enabled": True, "scopes": {"openid"}},
}
OAUTH2_PROVIDER = {**MFA_OPTIONS, "OAUTH2_VALIDATOR_CLASS": "tests.bff.issuer.Validator"}
ENABLE_LOCAL_ADMIN = False
BFF_HOSTS = {}
