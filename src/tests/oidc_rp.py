"""A local confidential RP using OAuthlib and a pinned-algorithm OIDC verifier."""

import base64
import secrets
from urllib.parse import urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.test import Client
from oauthlib.oauth2 import WebApplicationClient


def private_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def peer(*, csrf=False):
    return Client(enforce_csrf_checks=csrf, HTTP_HOST=urlsplit(settings.AUTH_ISSUER).netloc)


class RelyingParty:
    def __init__(self, product):
        self.id = "90nutmegs-" + product
        self.secret = secrets.token_urlsafe(32)
        self.callback = f"https://{product}.example.test/auth/callback"
        self.logout = f"https://{product}.example.test/signed-out"
        self.resource = settings.AUTH_ISSUER + f"/proof/{product}/"

    def post(self, endpoint, data):
        auth = base64.b64encode(f"{self.id}:{self.secret}".encode()).decode()
        return peer().post(
            endpoint,
            urlencode(data),
            content_type="application/x-www-form-urlencoded",
            secure=True,
            headers={"Authorization": "Basic " + auth},
        )


class Login:
    def __init__(self, rp):
        self.rp = rp
        self.client = WebApplicationClient(rp.id)
        self.state = secrets.token_urlsafe(32)
        self.nonce = secrets.token_urlsafe(32)
        self.verifier = self.client.create_code_verifier(64)

    def parameters(self):
        return {
            "client_id": self.rp.id,
            "redirect_uri": self.rp.callback,
            "response_type": "code",
            "scope": "openid qualification.read email",
            "resource": self.rp.resource,
            "state": self.state,
            "nonce": self.nonce,
            "code_challenge": self.client.create_code_challenge(self.verifier, "S256"),
            "code_challenge_method": "S256",
        }

    def read_callback(self, location):
        if location.partition("?")[0] != self.rp.callback or urlsplit(location).fragment:
            raise ValueError("Incorrect callback")
        return self.client.parse_request_uri_response(location, state=self.state)["code"]

    def exchange(self, endpoint, code, **overrides):
        fields = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.rp.callback,
            "code_verifier": self.verifier,
        }
        return self.rp.post(endpoint, {**fields, **overrides})

    def verify_id(self, encoded, jwks, *, issuer=None, audience=None):
        kid = jwt.get_unverified_header(encoded)["kid"]
        key = jwt.PyJWKSet.from_dict(jwks)[kid]
        claims = jwt.decode(
            encoded,
            key,
            algorithms=["RS256"],
            issuer=issuer or settings.AUTH_ISSUER,
            audience=audience or self.rp.id,
            options={"require": ["iss", "aud", "sub", "iat", "exp", "nonce"]},
        )
        if not secrets.compare_digest(claims["nonce"], self.nonce):
            raise jwt.InvalidTokenError("Incorrect nonce")
        return claims
