"""Three disposable confidential registrations and one local relying-party transaction."""

import base64
import secrets
from urllib.parse import urlencode, urlsplit

import jwt
from allauth.account.models import EmailAddress
from allauth.idp.oidc.models import Client as Registration
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.test import Client, TransactionTestCase, override_settings
from oauthlib.oauth2 import WebApplicationClient

from tests.identity_fixtures import account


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
        registration = Registration(id=self.id, name=product, type=Registration.Type.CONFIDENTIAL)
        registration.set_secret(self.secret)
        registration.set_redirect_uris([self.callback])
        registration.set_post_logout_redirect_uris([self.logout])
        registration.set_scopes(["openid", "qualification.read", "email"])
        registration.set_default_scopes(["openid"])
        registration.set_response_types([] if product == "admin" else ["code"])
        # Reserve Admin until the staff assurance gate.
        registration.set_grant_types(
            [] if product == "admin" else ["authorization_code", "refresh_token"]
        )
        registration.save()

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


class IssuerFixture(TransactionTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = private_key()
        cls.enterClassContext(override_settings(IDP_OIDC_PRIVATE_KEYS=[{"pem": cls.key}]))

    def setUp(self):
        self.user = account()
        EmailAddress.objects.create(
            user=self.user, email=self.user.email, primary=True, verified=True
        )
        self.browser = peer(csrf=True)
        self.browser.force_login(self.user)
        self.web = RelyingParty("web")
        self.studio = RelyingParty("studio")
        self.admin = RelyingParty("admin")
        self.metadata = self.browser.get("/.well-known/openid-configuration", secure=True).json()
        self.assertEqual(self.metadata["issuer"], settings.AUTH_ISSUER)

    def endpoint(self, name):
        url = urlsplit(self.metadata[name])
        self.assertEqual(f"{url.scheme}://{url.netloc}", settings.AUTH_ISSUER)
        return url.path

    def keys(self):
        return peer().get(self.endpoint("jwks_uri"), secure=True).json()

    def consent(self, login, *, scopes=("openid", "qualification.read"), action="grant"):
        endpoint = self.endpoint("authorization_endpoint")
        form = self.browser.get(endpoint, login.parameters(), secure=True)
        self.assertEqual(form.status_code, 200)
        fields = {
            "request": form.context["form"]["request"].value(),
            "scopes": scopes,
            "action": action,
        }
        response = self.submit_form(endpoint, form, fields)
        self.assertEqual(response.status_code, 302)
        return response["Location"]

    def submit_form(self, endpoint, page, fields):
        return self.browser.post(
            endpoint,
            {**fields, "csrfmiddlewaretoken": str(page.context["csrf_token"])},
            secure=True,
            headers={"Origin": settings.AUTH_ISSUER},
        )

    def issue(self, rp=None, *, scopes=("openid", "qualification.read")):
        login = Login(rp or self.web)
        code = login.read_callback(self.consent(login, scopes=scopes))
        response = login.exchange(self.endpoint("token_endpoint"), code)
        self.assertEqual(response.status_code, 200)
        return login, response.json()

    def inspect_token(self, rp, value):
        r = rp.post(self.endpoint("introspection_endpoint"), {"token": value})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def refresh(self, rp, value, **extra):
        return rp.post(
            self.endpoint("token_endpoint"),
            {
                "grant_type": "refresh_token",
                "refresh_token": value,
                **extra,
            },
        )

    def resource(self, rp, token):
        return peer().get(
            urlsplit(rp.resource).path, secure=True, headers={"Authorization": "Bearer " + token}
        )
