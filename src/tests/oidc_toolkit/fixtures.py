import secrets
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from django.conf import settings
from django.test import TransactionTestCase, override_settings
from oauth2_provider.models import get_application_model

from tests.oidc_rp import Login, RelyingParty, peer, private_key
from tests.test_public_accounts import verified


class Transaction(Login):
    def parameters(self):
        return {**super().parameters(), "scope": "openid qualification.read"}

    def read_callback(self, location):
        if parse_qs(urlsplit(location).query).get("iss") != [settings.AUTH_ISSUER]:
            raise ValueError("Incorrect authorization response issuer")
        return super().read_callback(location)


class Fixture(TransactionTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = private_key()
        cls.enterClassContext(
            override_settings(
                OAUTH2_PROVIDER={**settings.OAUTH2_PROVIDER, "OIDC_RSA_PRIVATE_KEY": cls.key}
            )
        )

    def setUp(self):
        self.user, self.password = verified()
        self.browser = self.sign_in()
        self.web, self.studio, self.admin = (self.register(p) for p in ("web", "studio", "admin"))
        self.metadata = peer().get("/.well-known/openid-configuration", secure=True).json()
        self.assertEqual(self.metadata["issuer"], settings.AUTH_ISSUER)

    def sign_in(self):
        browser = peer(csrf=True)
        browser.defaults["REMOTE_ADDR"] = "2001:db8:" + uuid4().hex[:4] + "::1"
        page = browser.get("/accounts/login/", secure=True)
        response = browser.post(
            "/_allauth/browser/v1/auth/login",
            {"email": self.user.email, "password": self.password},
            content_type="application/json",
            secure=True,
            headers={
                "Origin": settings.AUTH_ISSUER,
                "X-CSRFToken": str(page.context["csrf_token"]),
            },
        )
        self.assertEqual(response.status_code, 200)
        return browser

    rp_factory = staticmethod(RelyingParty)

    def register(self, product):
        rp = self.rp_factory(product)
        model = get_application_model()
        model.objects.create(
            name=product,
            client_id=rp.id,
            client_secret=rp.secret,
            client_type=model.CLIENT_CONFIDENTIAL,
            authorization_grant_type=model.GRANT_AUTHORIZATION_CODE,
            algorithm=model.RS256_ALGORITHM,
            redirect_uris=rp.callback,
            post_logout_redirect_uris=rp.logout,
        )
        return rp

    def endpoint(self, field):
        url = urlsplit(self.metadata[field])
        self.assertEqual(f"{url.scheme}://{url.netloc}", settings.AUTH_ISSUER)
        return url.path

    def keys(self):
        return peer().get(self.endpoint("jwks_uri"), secure=True).json()

    def submit(self, endpoint, page, changes):
        form = page.context["form"]
        fields = {f.name: f.value() for f in form.hidden_fields() if f.value() is not None}
        fields.update(changes, csrfmiddlewaretoken=str(page.context["csrf_token"]))
        return self.browser.post(
            endpoint, fields, secure=True, headers={"Origin": settings.AUTH_ISSUER}
        )

    def consent(self, login, *, scopes="openid qualification.read", allow=True):
        endpoint = self.endpoint("authorization_endpoint")
        form = self.browser.get(endpoint, {**login.parameters(), "scope": scopes}, secure=True)
        self.assertEqual(form.status_code, 200)
        response = self.submit(endpoint, form, {"allow": "Authorize"} if allow else {})
        self.assertEqual(response.status_code, 302)
        return response["Location"]

    def issue(self, rp=None, *, scopes="openid qualification.read"):
        login = Transaction(rp or self.web)
        code = login.read_callback(self.consent(login, scopes=scopes))
        response = login.exchange(self.endpoint("token_endpoint"), code)
        self.assertEqual(
            response.status_code, 200, response.content if response.status_code != 200 else ""
        )
        return login, response.json()

    def refresh(self, rp, value, **extra):
        return rp.post(
            self.endpoint("token_endpoint"),
            {"grant_type": "refresh_token", "refresh_token": value, **extra},
        )

    def resource(self, rp, value):
        return peer().get(
            urlsplit(rp.resource).path, secure=True, headers={"Authorization": "Bearer " + value}
        )

    def revoke(self, rp, value):
        return rp.post(
            self.endpoint("revocation_endpoint"),
            {"token": value, "token_type_hint": "refresh_token"},
        )

    def logout_params(self, rp, tokens):
        return {
            "id_token_hint": tokens["id_token"],
            "client_id": rp.id,
            "post_logout_redirect_uri": rp.logout,
            "state": secrets.token_urlsafe(24),
        }
