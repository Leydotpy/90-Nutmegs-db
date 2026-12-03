"""Historical allauth qualification profile and registrations."""

from urllib.parse import urlsplit

from allauth.account.models import EmailAddress
from allauth.idp.oidc.models import Client as Registration
from django.conf import settings
from django.test import TransactionTestCase, override_settings

from tests.identity_fixtures import account
from tests.oidc_rp import Login, RelyingParty, peer, private_key


class RegisteredParty(RelyingParty):
    def __init__(self, product):
        super().__init__(product)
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
        self.web = RegisteredParty("web")
        self.studio = RegisteredParty("studio")
        self.admin = RegisteredParty("admin")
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
