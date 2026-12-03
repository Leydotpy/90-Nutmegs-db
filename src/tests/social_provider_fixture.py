"""Test-only HTTP transport for the pinned Google and Apple code clients."""

import base64
import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import time
from urllib.parse import parse_qs

import jwt
from allauth.socialaccount.providers.google import views as google
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from requests import Response, Timeout


class ProviderFixture:
    def __init__(self):
        self.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.apple_client = ec.generate_private_key(ec.SECP256R1())
        self.kid = secrets.token_hex(6)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DJ-06C test key")])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(self.signer.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(hours=1))
            .not_valid_after(now + timedelta(hours=1))
            .sign(self.signer, hashes.SHA256())
        )
        self.certificate = cert.public_bytes(serialization.Encoding.PEM).decode()
        self.registrations = {
            "google": {"client_id": "google-central-test", "secret": secrets.token_urlsafe(32)},
            "apple": {
                "client_id": "example.service.test",
                "key": "TESTTEAM01",
                "secret": self.kid,
                "settings": {
                    "certificate_key": self.apple_client.private_bytes(
                        serialization.Encoding.PEM,
                        serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption(),
                    )
                    .decode()
                    .strip()
                },
            },
        }
        self.codes = {}
        self.lock = Lock()
        self.tokens = []
        self.requests = []
        self.failure = None

    def issue(self, params, provider, claims=None, signer=None, omit_token=False):
        now = int(time())
        identity = {
            "iss": {"google": "https://accounts.google.com", "apple": "https://appleid.apple.com"}[
                provider
            ],
            "aud": self.registrations[provider]["client_id"],
            "sub": secrets.token_urlsafe(20),
            "iat": now,
            "exp": now + 300,
            "nonce": params["nonce"],
            **(claims or {}),
        }
        code, access, refresh = (secrets.token_urlsafe(24) for _ in range(3))
        token = jwt.encode(
            identity, signer or self.signer, algorithm="RS256", headers={"kid": self.kid}
        )
        result = {"access_token": access, "refresh_token": refresh}
        if not omit_token:
            result["id_token"] = token
        self.tokens.extend([access, refresh, token])
        self.codes[code] = (params, result)
        return code

    def send(self, request, **kwargs):
        url = request.url
        self.requests.append((request.method, url, kwargs.get("timeout")))
        if self.failure == "timeout":
            raise Timeout()
        status = 200
        if self.failure == "unavailable":
            status, data = 503, {}
        elif url == google.CERTS_URL:
            data = {self.kid: self.certificate}
        elif url == "https://appleid.apple.com/auth/keys":
            jwk = jwt.algorithms.RSAAlgorithm.to_jwk(self.signer.public_key(), as_dict=True)
            data = {"keys": [{**jwk, "kid": self.kid, "alg": "RS256"}]}
        elif url in (google.ACCESS_TOKEN_URL, "https://appleid.apple.com/auth/token"):
            assert request.method == "POST"
            fields = {k: v[0] for k, v in parse_qs(request.body).items()}
            with self.lock:
                issued = self.codes.pop(fields["code"], None)
            if issued is None:
                status, data = 400, {}
            else:
                params, data = issued
                assert fields["redirect_uri"] == params["redirect_uri"]
                assert fields["client_id"] == params["client_id"]
                if url == google.ACCESS_TOKEN_URL:
                    assert fields["client_secret"] == self.registrations["google"]["secret"]
                    digest = hashlib.sha256(fields["code_verifier"].encode()).digest()
                    assert (
                        base64.urlsafe_b64encode(digest).decode().rstrip("=")
                        == params["code_challenge"]
                    )
                else:
                    client_claims = jwt.decode(
                        fields["client_secret"],
                        self.apple_client.public_key(),
                        algorithms=["ES256"],
                        audience="https://appleid.apple.com",
                        issuer="TESTTEAM01",
                    )
                    assert client_claims["sub"] == fields["client_id"]
        else:
            raise AssertionError("Unexpected provider destination")
        response = Response()
        response.status_code = status
        response.url, response.request = url, request
        response.headers["Content-Type"] = "application/json"
        response._content = json.dumps(data).encode()
        return response
