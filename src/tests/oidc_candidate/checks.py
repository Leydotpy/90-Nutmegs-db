"""Candidate protocol checks and the separate, mandatory release-policy assertion."""

import secrets
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import jwt
from allauth.headless.tokens.strategies.sessions import SessionTokenStrategy
from django.conf import settings
from django.test import override_settings
from django.utils import timezone
from oauthlib.oauth2 import MismatchingStateError

from domains.identity.models import StatusAction
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator
from tests.social_provider_fixture import ProviderFixture
from tests.test_public_accounts import parallel

from .fixtures import IssuerFixture, Login, peer, private_key


class ProtocolChecks(IssuerFixture):
    def test_discovery_static_clients_and_actual_grants(self):
        for name in (
            "authorization_endpoint",
            "token_endpoint",
            "jwks_uri",
            "end_session_endpoint",
            "introspection_endpoint",
            "revocation_endpoint",
            "userinfo_endpoint",
        ):
            self.endpoint(name)
        self.assertEqual(self.metadata["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(
            self.metadata["token_endpoint_auth_methods_supported"], ["client_secret_basic"]
        )
        self.assertNotIn("registration_endpoint", self.metadata)
        self.assertNotIn("client_id_metadata_document_supported", self.metadata)
        for rp in (self.web, self.studio, self.admin):
            response = rp.post(
                self.endpoint("token_endpoint"), {"grant_type": "client_credentials"}
            )
            self.assertEqual(response.status_code, 400)
        reserved = self.browser.get(
            self.endpoint("authorization_endpoint"), Login(self.admin).parameters(), secure=True
        )
        self.assertNotIn("code", parse_qs(urlsplit(reserved.get("Location", "")).query))
        if reserved.status_code == 200:
            self.assertTemplateUsed(reserved, "idp/oidc/error.html")
        else:
            self.assertIn("error", parse_qs(urlsplit(reserved["Location"]).query))
        for rp in (self.web, self.studio):
            flow, tokens = self.issue(rp)
            claims = flow.verify_id(tokens["id_token"], self.keys())
            self.assertEqual(claims["sub"], str(self.user.pk))
            self.assertLessEqual(claims["exp"] - claims["iat"], 300)
            info = self.inspect_token(rp, tokens["access_token"])
            self.assertTrue(info["active"])
            self.assertEqual(
                (info["iss"], info["sub"], info["aud"], info["client_id"], info["token_type"]),
                (settings.AUTH_ISSUER, str(self.user.pk), [rp.resource], rp.id, "access_token"),
            )
            self.assertEqual(set(info["scope"].split()), {"openid", "qualification.read"})
            self.assertLessEqual(info["exp"] - info["iat"], 300)
            self.assertEqual(
                self.resource(rp, tokens["access_token"]).json(), {"sub": str(self.user.pk)}
            )

    def test_consent_state_nonce_and_id_token_validation(self):
        flow = Login(self.web)
        denied = self.consent(flow, action="cancel")
        fields = parse_qs(urlsplit(denied).query)
        self.assertEqual(fields["error"], ["access_denied"])
        self.assertTrue(secrets.compare_digest(fields["state"][0], flow.state))
        location = self.consent(flow)
        other = Login(self.web)
        with self.assertRaises(MismatchingStateError):
            other.read_callback(location)
        code = flow.read_callback(location)
        response = flow.exchange(self.endpoint("token_endpoint"), code)
        self.assertEqual(response.status_code, 200)
        encoded = response.json()["id_token"]
        keys = self.keys()
        self.assertEqual(flow.verify_id(encoded, keys)["sub"], str(self.user.pk))
        for overrides in ({"audience": self.studio.id}, {"issuer": "https://other.example.test"}):
            with self.assertRaises(jwt.InvalidTokenError):
                flow.verify_id(encoded, keys, **overrides)
        with self.assertRaises(jwt.InvalidTokenError):
            other.verify_id(encoded, keys)
        # Keep the issued header and claims, but damage the signature for the RP verifier.
        payload, signature = encoded.rsplit(".", 1)
        first = "A" if signature[0] != "A" else "B"
        with self.assertRaises(jwt.InvalidSignatureError):
            flow.verify_id(payload + "." + first + signature[1:], keys)
        with patch("jwt.api_jwt.datetime", wraps=timezone.datetime) as clock:
            clock.now.return_value = timezone.now() + timedelta(minutes=6)
            with self.assertRaises(jwt.ExpiredSignatureError):
                flow.verify_id(encoded, keys)

    def test_registered_redirect_and_verifier(self):
        login = Login(self.web)
        authorize = self.endpoint("authorization_endpoint")
        params = login.parameters()
        response = self.browser.get(
            authorize, {**params, "redirect_uri": self.studio.callback}, secure=True
        )
        self.assertNotIn("Location", response)
        self.assertTemplateUsed(response, "idp/oidc/error.html")
        response = self.browser.get(
            authorize, {**params, "code_challenge_method": "plain"}, secure=True
        )
        self.assertNotIn("code", parse_qs(urlsplit(response.get("Location", "")).query))
        for verifier in ("", secrets.token_urlsafe(48)):
            code = login.read_callback(self.consent(login))
            rejected = login.exchange(self.endpoint("token_endpoint"), code, code_verifier=verifier)
            self.assertEqual(rejected.status_code, 400)
            self.assertNotIn("access_token", rejected.json())
        code = login.read_callback(self.consent(login))
        wrong_client = self.studio.post(
            self.endpoint("token_endpoint"),
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.web.callback,
                "code_verifier": login.verifier,
            },
        )
        self.assertEqual(wrong_client.status_code, 400)

    def test_authorization_code_expires_after_sixty_seconds(self):
        flow = Login(self.web)
        code = flow.read_callback(self.consent(flow))
        with patch(
            "django.utils.timezone.now", return_value=timezone.now() + timedelta(seconds=61)
        ):
            response = flow.exchange(self.endpoint("token_endpoint"), code)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_grant")

    def test_single_authorization_code_under_concurrent_delivery(self):
        flow = Login(self.web)
        code = flow.read_callback(self.consent(flow))
        endpoint = self.endpoint("token_endpoint")

        def exchange():
            return flow.exchange(endpoint, code).status_code

        self.assertCountEqual(parallel(exchange, exchange), [200, 400])

    def test_opaque_access_requires_resource_client_scope_and_live_user(self):
        _, tokens = self.issue()
        access = tokens["access_token"]
        self.assertEqual(self.resource(self.web, access).status_code, 200)
        self.assertEqual(self.resource(self.studio, access).status_code, 403)
        self.assertFalse(self.inspect_token(self.studio, access)["active"])
        provider = ProviderFixture()
        provider.issue({"nonce": secrets.token_urlsafe(32)}, "google")
        metadata_request = self.browser.get(
            "/.well-known/openid-configuration", secure=True
        ).wsgi_request
        headless = SessionTokenStrategy().create_session_token(metadata_request)
        for other in (
            *provider.tokens,
            tokens["id_token"],
            tokens["refresh_token"],
            headless,
            secrets.token_urlsafe(32),
        ):
            self.assertEqual(self.resource(self.web, other).status_code, 401)
        _, limited = self.issue(scopes=["openid"])
        self.assertEqual(self.resource(self.web, limited["access_token"]).status_code, 403)
        set_account_status(
            actor=status_operator(), user_id=self.user.pk, action=StatusAction.SUSPEND
        )
        self.assertIn(self.resource(self.web, access).status_code, (401, 403))
        self.assertFalse(self.inspect_token(self.web, access)["active"])

    def test_rotation_scope_reduction_expiry_and_explicit_revocation(self):
        _, tokens = self.issue()
        first = tokens["refresh_token"]
        self.assertTrue(
            0 < tokens["refresh_expires_in"] <= settings.IDP_OIDC_REFRESH_TOKEN_EXPIRES_IN
        )
        refreshed = self.refresh(self.web, first, scope="openid")
        self.assertEqual(refreshed.status_code, 200)
        fresh = refreshed.json()
        self.assertFalse(secrets.compare_digest(first, fresh["refresh_token"]))
        self.assertFalse(self.inspect_token(self.web, first)["active"])
        self.assertEqual(self.inspect_token(self.web, fresh["access_token"])["scope"], "openid")
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(hours=2)):
            self.assertFalse(self.inspect_token(self.web, fresh["refresh_token"])["active"])
            self.assertFalse(self.inspect_token(self.web, fresh["access_token"])["active"])
        revoked = self.web.post(
            self.endpoint("revocation_endpoint"),
            {
                "token": fresh["refresh_token"],
                "token_type_hint": "refresh_token",
            },
        )
        self.assertEqual(revoked.status_code, 200)
        for value in (fresh["refresh_token"], fresh["access_token"], tokens["access_token"]):
            self.assertFalse(self.inspect_token(self.web, value)["active"])

    def test_logout_uses_registered_post_logout_url(self):
        _, tokens = self.issue()
        endpoint = self.endpoint("end_session_endpoint")
        params = {
            "client_id": self.web.id,
            "id_token_hint": tokens["id_token"],
            "post_logout_redirect_uri": self.web.logout,
            "state": secrets.token_urlsafe(24),
        }
        invalid = self.browser.get(
            endpoint, {**params, "post_logout_redirect_uri": self.studio.logout}, secure=True
        )
        self.assertNotIn("Location", invalid)
        self.assertIn("_auth_user_id", self.browser.session)
        page = self.browser.get(endpoint, params, secure=True)
        self.assertEqual(page.status_code, 200)
        valid = self.submit_form(endpoint, page, {**params, "action": "logout"})
        self.assertEqual(valid.status_code, 302)
        self.assertEqual(valid["Location"].partition("?")[0], self.web.logout)
        self.assertEqual(parse_qs(urlsplit(valid["Location"]).query)["state"], [params["state"]])
        self.assertNotIn("_auth_user_id", self.browser.session)
        for field in ("access_token", "refresh_token"):
            self.assertFalse(self.inspect_token(self.web, tokens[field])["active"])

    def test_jwks_overlap_signing_switch_and_retirement(self):
        flow, first = self.issue()
        base = timezone.now()
        old = {"pem": self.key, "issued_at": base - timedelta(days=1)}
        new = {"pem": private_key(), "issued_at": base}
        with override_settings(IDP_OIDC_PRIVATE_KEYS=[old, new]):
            keys = self.keys()
            self.assertEqual(len(keys["keys"]), 2)
            flow.verify_id(first["id_token"], keys)
            fresh_flow, fresh = self.issue()
            fresh_flow.verify_id(fresh["id_token"], keys)
            self.assertNotEqual(
                jwt.get_unverified_header(first["id_token"])["kid"],
                jwt.get_unverified_header(fresh["id_token"])["kid"],
            )
        with override_settings(IDP_OIDC_PRIVATE_KEYS=[new]):
            response = peer().get(self.endpoint("jwks_uri"), secure=True)
            self.assertIn("max-age=30", response["Cache-Control"])
            keys = response.json()
            self.assertEqual(len(keys["keys"]), 1)
            fresh_flow.verify_id(fresh["id_token"], keys)
            with self.assertRaises(KeyError):
                flow.verify_id(first["id_token"], keys)


class GrantDeadline(IssuerFixture):
    @override_settings(IDP_OIDC_REFRESH_TOKEN_EXPIRES_IN=12 * 60 * 60)
    def test_rotation_preserves_absolute_authorization_deadline(self):
        # One ordinary renewal. Compare issuer-reported deadlines in the same clock domain.
        start = timezone.now()
        with patch("django.utils.timezone.now", return_value=start):
            _, issued = self.issue(self.studio)
            initial = self.inspect_token(self.studio, issued["refresh_token"])
        self.assertAlmostEqual(initial["exp"] - initial["iat"], 12 * 60 * 60, delta=1)
        with patch("django.utils.timezone.now", return_value=start + timedelta(minutes=5)):
            renewed = self.refresh(self.studio, issued["refresh_token"])
            self.assertEqual(renewed.status_code, 200)
            rotated = self.inspect_token(self.studio, renewed.json()["refresh_token"])
        self.assertTrue(initial["active"] and rotated["active"])
        extension = rotated["exp"] - initial["exp"]
        self.assertLessEqual(
            extension, 0, f"Rotation extended the original deadline by {extension}s"
        )
