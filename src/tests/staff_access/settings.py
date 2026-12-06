"""DJ-06G wiring against the real issuer; activation remains a separate decision."""

from tests.bff.settings import *  # noqa: F403
from tests.bff.settings import AUTH_ISSUER, ISSUER_CLIENTS, OAUTH2_PROVIDER

ROOT_URLCONF = "tests.staff_access.urls"
STAFF_SCOPES = {"openid", "staff.read", "staff.manage", "staff.action"}
ISSUER_CLIENTS = {
    **ISSUER_CLIENTS,
    "90nutmegs-admin": {
        **ISSUER_CLIENTS["90nutmegs-admin"],
        "scopes": STAFF_SCOPES,
        "resource": AUTH_ISSUER + "/api/v1/staff/",
    },
}
OAUTH2_PROVIDER = {
    **OAUTH2_PROVIDER,
    "SCOPES": {**OAUTH2_PROVIDER["SCOPES"], **{s: s for s in STAFF_SCOPES}},
    "OAUTH2_VALIDATOR_CLASS": "tests.staff_access.issuer.Validator",
}
