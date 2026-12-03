"""One server-side registration per enabled upstream provider and environment."""

import os
import re

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from config import environment as env


def _configured(prefix: str, fields: tuple[str, ...]) -> bool:
    return any(
        env.PREFIX + prefix + field + suffix in os.environ
        for field in fields
        for suffix in ("", "_FILE")
    )


def _identifier(name: str) -> str:
    value = env.value(name)
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,191}", value):
        raise env.invalid(name, "requires one provider identifier")
    return value


def registrations() -> dict:
    result: dict[str, dict] = {}
    if _configured("GOOGLE_", ("CLIENT_ID", "CLIENT_SECRET")):
        result["google"] = {
            "client_id": _identifier("GOOGLE_CLIENT_ID"),
            "secret": env.secret("GOOGLE_CLIENT_SECRET"),
        }
    if _configured("APPLE_", ("CLIENT_ID", "TEAM_ID", "KEY_ID", "PRIVATE_KEY")):
        private_key = env.secret("APPLE_PRIVATE_KEY")
        try:
            key = load_pem_private_key(private_key.encode(), password=None)
        except ValueError, TypeError, UnsupportedAlgorithm:
            raise env.invalid("APPLE_PRIVATE_KEY", "requires a valid P-256 signing key") from None
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise env.invalid("APPLE_PRIVATE_KEY", "requires a P-256 signing key")
        result["apple"] = {
            "client_id": _identifier("APPLE_CLIENT_ID"),
            "key": _identifier("APPLE_TEAM_ID"),
            "secret": _identifier("APPLE_KEY_ID"),
            "settings": {"certificate_key": private_key},
        }
    return result
