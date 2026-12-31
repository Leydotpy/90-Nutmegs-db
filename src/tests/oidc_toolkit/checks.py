import secrets
from datetime import timedelta
from time import monotonic
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from allauth.headless.tokens.strategies.sessions import SessionTokenStrategy
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from django.utils import timezone
from oauthlib.oauth2 import MismatchingStateError

from domains.identity.models import StatusAction
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator
from tests.oidc_rp import peer, private_key
from tests.social_provider_fixture import ProviderFixture
from tests.test_public_accounts import delivered_code, mailbox, parallel, verified

from .fixtures import Fixture, Transaction
from .models import GrantWindow
from .policy import refresh_record


class GrantDeadline(Fixture):
    def test_rotations_preserve_sign_in_deadline_and_clip_the_last_tokens(self):
        flow, tokens = self.issue(self.studio)
        claims = flow.verify_id(tokens["id_token"], self.keys())
        deadline = tokens["authorization_expires_at"]
        self.assertEqual(deadline, claims["auth_time"] + 12 * 3600)
        end = timezone.datetime.fromtimestamp(deadline, timezone.get_current_timezone())
        sign_in = end - timedelta(hours=12)
        # A renewal at minute five, then within each idle window until the original deadline.
        for minute in range(5, 720, 25):
            with patch(
                "django.utils.timezone.now", return_value=sign_in + timedelta(minutes=minute)
            ):
                refreshed = self.refresh(self.studio, tokens["refresh_token"], scope="openid")
                self.assertEqual(
                    refreshed.status_code,
                    200,
                    refreshed.content if refreshed.status_code != 200 else "",
                )
                tokens = refreshed.json()
                self.assertEqual(tokens["authorization_expires_at"], deadline)
                self.assertEqual(tokens["scope"], "openid")
        with patch("django.utils.timezone.now", return_value=end - timedelta(seconds=5)):
            response = self.refresh(self.studio, tokens["refresh_token"])
            self.assertEqual(response.status_code, 200)
            final = response.json()
            self.assertLessEqual(final["expires_in"], 5)
            self.assertLessEqual(final["refresh_expires_in"], 5)
            self.assertEqual(final["authorization_expires_at"], deadline)
            # A second authorization in the same browser also inherits the original sign-in.
            late_flow, late = self.issue(self.studio)
            late_claims = late_flow.verify_id(late["id_token"], self.keys())
            self.assertEqual(late_claims["exp"], deadline)
            self.assertEqual(late_claims["auth_time"], claims["auth_time"])
            self.assertLessEqual(
                refresh_record(
                    late["refresh_token"], GrantWindow.objects.first().client
                ).access_token.expires,
                end,
            )
        with patch("django.utils.timezone.now", return_value=end):
            self.assertEqual(self.refresh(self.studio, final["refresh_token"]).status_code, 400)
            self.assertEqual(self.resource(self.studio, final["access_token"]).status_code, 401)

    def test_listener_idle_absolute_and_studio_idle(self):
        for rp, idle, absolute in (
            (self.web, timedelta(days=7), 30 * 86400),
            (self.studio, timedelta(minutes=30), 12 * 3600),
        ):
            flow, tokens = self.issue(rp)
            claims = flow.verify_id(tokens["id_token"], self.keys())
            self.assertEqual(tokens["authorization_expires_at"], claims["auth_time"] + absolute)
            self.assertEqual(tokens["refresh_expires_in"], idle.total_seconds())
            with patch("django.utils.timezone.now", return_value=timezone.now() + idle):
                self.assertEqual(self.refresh(rp, tokens["refresh_token"]).status_code, 400)

    def test_missing_origin_and_immutable_storage(self):
        _, tokens = self.issue()
        window = GrantWindow.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            GrantWindow.objects.filter(pk=window.pk).update(
                expires_at=window.expires_at + timedelta(hours=1)
            )
        GrantWindow.objects.filter(pk=window.pk).delete()
        self.assertEqual(self.resource(self.web, tokens["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, tokens["refresh_token"]).status_code, 400)
        self.browser = peer(csrf=True)
        self.browser.force_login(self.user)
        denied = self.consent(Transaction(self.studio))
        self.assertEqual(parse_qs(urlsplit(denied).query)["error"], ["access_denied"])

    def test_central_session_idle_and_absolute_limits(self):
        flow, issued = self.issue()
        claims = flow.verify_id(issued["id_token"], self.keys())
        start = timezone.datetime.fromtimestamp(
            claims["auth_time"], timezone.get_current_timezone()
        )
        with patch("django.utils.timezone.now", return_value=start + timedelta(days=7, seconds=5)):
            self.assertEqual(
                parse_qs(urlsplit(self.consent(Transaction(self.web))).query)["error"],
                ["access_denied"],
            )
        # A regularly used browser can authorize only until its original 30-day maximum.
        for day in (6, 12, 18, 24, 29):
            with patch("django.utils.timezone.now", return_value=start + timedelta(days=day)):
                self.assertEqual(
                    self.issue()[1]["authorization_expires_at"], issued["authorization_expires_at"]
                )
        with patch("django.utils.timezone.now", return_value=start + timedelta(days=30)):
            self.assertEqual(
                parse_qs(urlsplit(self.consent(Transaction(self.web))).query)["error"],
                ["access_denied"],
            )


class ProtocolChecks(Fixture):
    def test_static_metadata_and_only_registered_confidential_flows(self):
        for field in (
            "authorization_endpoint",
            "token_endpoint",
            "jwks_uri",
            "end_session_endpoint",
            "revocation_endpoint",
            "userinfo_endpoint",
        ):
            self.endpoint(field)
        self.assertEqual(self.metadata["response_types_supported"], ["code"])
        self.assertEqual(self.metadata["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(
            self.metadata["token_endpoint_auth_methods_supported"], ["client_secret_basic"]
        )
        self.assertEqual(self.metadata["id_token_signing_alg_values_supported"], ["RS256"])
        self.assertEqual(peer().get("/.well-known/openid-configuration").status_code, 400)
        with override_settings(ALLOWED_HOSTS=["alternate.example.test"]):
            self.assertEqual(
                peer()
                .get(
                    "/.well-known/openid-configuration",
                    secure=True,
                    HTTP_HOST="alternate.example.test",
                )
                .status_code,
                400,
            )
        self.assertNotIn("registration_endpoint", self.metadata)
        self.assertFalse(self.metadata["client_id_metadata_document_supported"])
        for path in ("/register/", "/applications/register/", "/introspect/"):
            self.assertEqual(peer().get(path, secure=True).status_code, 404)
        for rp in (self.web, self.studio, self.admin):
            for grant in ("client_credentials", "password"):
                self.assertEqual(
                    rp.post(self.endpoint("token_endpoint"), {"grant_type": grant}).status_code, 400
                )
        for rp in (self.web, self.studio):
            flow, tokens = self.issue(rp)
            claims = flow.verify_id(tokens["id_token"], self.keys())
            self.assertEqual(claims["sub"], str(self.user.pk))
            self.assertLessEqual(claims["exp"] - claims["iat"], 300)
            self.assertLessEqual(tokens["expires_in"], 300)
            self.assertEqual(
                self.resource(rp, tokens["access_token"]).json(), {"sub": claims["sub"]}
            )
            info = peer().get(
                self.endpoint("userinfo_endpoint"),
                secure=True,
                headers={"Authorization": "Bearer " + tokens["access_token"]},
            )
            self.assertEqual(info.json(), {"sub": claims["sub"]})
        self.assertEqual(
            self.browser.get(
                self.endpoint("authorization_endpoint"),
                Transaction(self.admin).parameters(),
                secure=True,
            ).status_code,
            400,
        )
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.assertEqual(
            self.browser.get(
                self.endpoint("authorization_endpoint"),
                Transaction(self.admin).parameters(),
                secure=True,
            ).status_code,
            400,
        )

    def test_authorization_and_token_request_boundaries(self):
        flow = Transaction(self.web)
        endpoint = self.endpoint("authorization_endpoint")
        for key, value in (
            ("code_challenge", ""),
            ("code_challenge_method", "plain"),
            ("nonce", ""),
            ("state", ""),
            ("redirect_uri", self.web.callback + "?extra=1"),
            ("redirect_uri", self.studio.callback),
            ("response_type", "token"),
            ("resource", self.studio.resource),
        ):
            page = self.browser.get(endpoint, {**flow.parameters(), key: value}, secure=True)
            self.assertEqual(page.status_code, 400)
            self.assertNotIn("Location", page)
        disallowed = self.browser.get(
            endpoint, {**flow.parameters(), "scope": "openid studio.read"}, secure=True
        )
        self.assertIn("invalid_scope", disallowed.get("Location", ""))
        code = flow.read_callback(self.consent(flow))
        token = self.endpoint("token_endpoint")
        for verifier in ("", secrets.token_urlsafe(48)):
            self.assertEqual(flow.exchange(token, code, code_verifier=verifier).status_code, 400)
        fields = {
            "grant_type": "authorization_code",
            "redirect_uri": self.web.callback,
            "code_verifier": flow.verifier,
            "code": code,
        }
        self.assertEqual(self.studio.post(token, fields).status_code, 400)
        response = peer().post(
            token,
            urlencode({**fields, "client_id": self.web.id, "client_secret": self.web.secret}),
            content_type="application/x-www-form-urlencoded",
            secure=True,
        )
        self.assertIn(response.status_code, (400, 401))
        self.assertEqual(flow.exchange(token, code, resource=self.studio.resource).status_code, 400)
        self.assertEqual(flow.exchange(token, code).status_code, 200)

    def test_consent_and_rp_validates_issuer_audience_state_nonce_signature_expiry(self):
        flow = Transaction(self.web)
        callback = parse_qs(urlsplit(self.consent(flow, allow=False)).query)
        self.assertEqual(callback["error"], ["access_denied"])
        self.assertEqual(callback["state"], [flow.state])
        location = self.consent(flow)
        other = Transaction(self.web)
        with self.assertRaises(MismatchingStateError):
            other.read_callback(location)
        with self.assertRaises(ValueError):
            flow.read_callback(location.replace("iss=", "other="))
        code = flow.read_callback(location)
        encoded = flow.exchange(self.endpoint("token_endpoint"), code).json()["id_token"]
        keys = self.keys()
        self.assertEqual(flow.verify_id(encoded, keys)["nonce"], flow.nonce)
        for checks in ({"audience": self.studio.id}, {"issuer": "https://other.example.test"}):
            with self.assertRaises(jwt.InvalidTokenError):
                flow.verify_id(encoded, keys, **checks)
        with self.assertRaises(jwt.InvalidTokenError):
            other.verify_id(encoded, keys)
        # The RP must trust the configured key set for this issuer.

        replacement = load_pem_private_key(private_key().encode(), password=None).public_key()
        wrong_key = jwt.algorithms.RSAAlgorithm.to_jwk(replacement, as_dict=True)
        wrong_key["kid"] = jwt.get_unverified_header(encoded)["kid"]
        with self.assertRaises(jwt.InvalidSignatureError):
            flow.verify_id(encoded, {"keys": [wrong_key]})
        with patch("jwt.api_jwt.datetime", wraps=timezone.datetime) as clock:
            clock.now.return_value = timezone.now() + timedelta(minutes=6)
            with self.assertRaises(jwt.ExpiredSignatureError):
                flow.verify_id(encoded, keys)

    def test_consent_cannot_expand_the_requested_scopes(self):
        flow = Transaction(self.web)
        endpoint = self.endpoint("authorization_endpoint")
        page = self.browser.get(endpoint, {**flow.parameters(), "scope": "openid"}, secure=True)
        self.assertEqual(
            self.submit(
                endpoint, page, {"allow": True, "scope": "openid qualification.read"}
            ).status_code,
            400,
        )
        page = self.browser.get(endpoint, flow.parameters(), secure=True)
        response = self.submit(endpoint, page, {"allow": True, "scope": "openid"})
        code = flow.read_callback(response["Location"])
        tokens = flow.exchange(self.endpoint("token_endpoint"), code).json()
        self.assertEqual(tokens["scope"], "openid")
        self.assertEqual(self.resource(self.web, tokens["access_token"]).status_code, 403)

    def test_subject_survives_verified_email_change_and_is_shared_across_permitted_clients(self):
        flow, tokens = self.issue()
        expected = flow.verify_id(tokens["id_token"], self.keys())["sub"]
        email = mailbox()

        def account_post(path, fields):
            page = self.browser.get("/accounts/email/", secure=True)
            return self.browser.post(
                "/_allauth/browser/v1/" + path,
                fields,
                content_type="application/json",
                secure=True,
                headers={
                    "Origin": settings.AUTH_ISSUER,
                    "X-CSRFToken": str(page.context["csrf_token"]),
                },
            )

        self.assertEqual(
            account_post("auth/reauthenticate", {"password": self.password}).status_code, 200
        )
        self.assertEqual(account_post("account/email", {"email": email}).status_code, 200)
        self.assertEqual(
            account_post("auth/email/verify", {"key": delivered_code(email)}).status_code, 200
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, email)
        self.browser = self.sign_in()
        for rp in (self.web, self.studio):
            login, after = self.issue(rp)
            self.assertEqual(login.verify_id(after["id_token"], self.keys())["sub"], expected)

    def test_single_use_and_concurrent_code_delivery(self):
        flow = Transaction(self.web)
        code = flow.read_callback(self.consent(flow))
        token = self.endpoint("token_endpoint")

        def exchange():
            return flow.exchange(token, code).status_code

        self.assertCountEqual(parallel(exchange, exchange), [200, 400])
        self.assertEqual(exchange(), 400)
        code = flow.read_callback(self.consent(flow))
        with patch(
            "django.utils.timezone.now", return_value=timezone.now() + timedelta(seconds=61)
        ):
            self.assertEqual(exchange(), 400)

    def test_resource_scope_credential_purpose_and_live_user(self):
        _, tokens = self.issue()
        access = tokens["access_token"]
        self.assertEqual(self.resource(self.web, access).status_code, 200)
        self.assertEqual(self.resource(self.studio, access).status_code, 401)
        provider = ProviderFixture()
        provider.issue({"nonce": secrets.token_urlsafe(32)}, "google")
        headless = SessionTokenStrategy().create_session_token(
            self.browser.get("/.well-known/openid-configuration", secure=True).wsgi_request
        )
        for value in (*provider.tokens, headless, tokens["id_token"], tokens["refresh_token"]):
            self.assertEqual(self.resource(self.web, value).status_code, 401)
        with patch(
            "django.utils.timezone.now", return_value=timezone.now() + timedelta(seconds=301)
        ):
            self.assertEqual(self.resource(self.web, access).status_code, 401)
        _, limited = self.issue(scopes="openid")
        self.assertEqual(self.resource(self.web, limited["access_token"]).status_code, 403)
        self.assertEqual(
            self.refresh(
                self.web, limited["refresh_token"], scope="openid qualification.read"
            ).status_code,
            400,
        )
        set_account_status(
            actor=status_operator(), user_id=self.user.pk, action=StatusAction.SUSPEND
        )
        self.assertEqual(self.resource(self.web, access).status_code, 401)
        self.assertEqual(self.refresh(self.web, tokens["refresh_token"]).status_code, 400)

    def test_browser_session_cannot_supply_or_override_the_resource_subject(self):
        subject = str(self.user.pk)
        _, tokens = self.issue(self.web)
        self.user, self.password = verified()
        other = self.sign_in()
        path = urlsplit(self.web.resource).path
        self.assertNotEqual(subject, str(self.user.pk))
        self.assertEqual(other.get(path, secure=True).status_code, 401)

        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        response = other.get(path, secure=True, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"sub": subject})

        self.assertEqual(self.revoke(self.web, tokens["refresh_token"]).status_code, 200)
        self.assertEqual(other.get(path, secure=True, headers=headers).status_code, 401)
        self.assertEqual(other.session["_auth_user_id"], str(self.user.pk))

    def test_rotation_reuse_closes_own_family(self):
        _, tokens = self.issue()
        _, independent = self.issue(self.studio)
        first = tokens["refresh_token"]
        self.assertEqual(self.refresh(self.studio, first).status_code, 400)
        self.assertEqual(
            self.refresh(self.web, first, resource=self.studio.resource).status_code, 400
        )
        new = self.refresh(self.web, first, scope="openid").json()
        self.assertNotEqual(first, new["refresh_token"])
        self.assertEqual(new["scope"], "openid")
        self.assertEqual(self.resource(self.web, new["access_token"]).status_code, 403)
        self.assertEqual(self.refresh(self.web, first).status_code, 400)
        self.assertEqual(self.refresh(self.web, new["refresh_token"]).status_code, 400)
        self.assertEqual(self.resource(self.web, new["access_token"]).status_code, 401)
        self.assertEqual(self.resource(self.studio, independent["access_token"]).status_code, 200)

    def test_concurrent_refresh_retry_closes_family(self):
        _, first = self.issue()

        def renew():
            response = self.refresh(self.web, first["refresh_token"])
            return response.status_code, response.json()

        outputs = parallel(renew, renew)
        self.assertCountEqual([status for status, _ in outputs], [200, 400])
        fresh = next(result for status, result in outputs if status == 200)
        self.assertEqual(self.refresh(self.web, fresh["refresh_token"]).status_code, 400)

    def test_local_revocation_and_global_logout_across_registered_clients(self):
        _, web = self.issue()
        _, studio = self.issue(self.studio)
        rotated = self.refresh(self.web, web["refresh_token"]).json()
        self.assertEqual(self.revoke(self.studio, web["refresh_token"]).status_code, 200)
        self.assertEqual(self.resource(self.web, rotated["access_token"]).status_code, 200)
        self.assertEqual(self.revoke(self.web, web["refresh_token"]).status_code, 200)
        self.assertEqual(self.resource(self.web, rotated["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, rotated["refresh_token"]).status_code, 400)
        self.assertEqual(self.resource(self.studio, studio["access_token"]).status_code, 200)
        _, web = self.issue()
        pre_logout = Transaction(self.web)
        pending = pre_logout.read_callback(self.consent(pre_logout))
        second_browser = self.sign_in()
        endpoint = self.endpoint("end_session_endpoint")
        params = self.logout_params(self.web, web)
        for uri in (self.studio.logout, self.web.logout + "?more=1"):
            invalid = self.browser.get(
                endpoint, {**params, "post_logout_redirect_uri": uri}, secure=True
            )
            self.assertNotIn("Location", invalid)
        form = self.browser.get(endpoint, params, secure=True)
        self.assertEqual(form.status_code, 200)
        self.assertEqual(
            self.browser.post(endpoint, {**params, "allow": True}, secure=True).status_code, 403
        )
        start = monotonic()
        result = self.submit(endpoint, form, {**params, "allow": True})
        self.assertEqual(result.status_code, 302)
        self.assertEqual(result["Location"].partition("?")[0], self.web.logout)
        self.assertEqual(parse_qs(urlsplit(result["Location"]).query)["state"], [params["state"]])
        self.assertNotIn("_auth_user_id", self.browser.session)
        for rp, tokens in ((self.web, web), (self.studio, studio)):
            self.assertEqual(self.resource(rp, tokens["access_token"]).status_code, 401)
            self.assertEqual(self.refresh(rp, tokens["refresh_token"]).status_code, 400)
        elapsed = monotonic() - start
        self.assertLess(elapsed, 60)
        print(f"Both clients denied access and renewal after global logout in {elapsed:.3f}s.")
        self.assertEqual(
            pre_logout.exchange(self.endpoint("token_endpoint"), pending).status_code, 400
        )
        self.browser = second_browser
        self.assertEqual(
            parse_qs(urlsplit(self.consent(Transaction(self.web))).query)["error"],
            ["access_denied"],
        )
        self.browser = self.sign_in()
        self.issue()

    def test_qualification_migration_round_trip_preserves_account_and_closes_old_grants(self):
        _, tokens = self.issue()
        migrations = MigrationExecutor(connection)
        leaf = migrations.loader.graph.leaf_nodes("oidc_toolkit")
        try:
            migrations.migrate([("oidc_toolkit", None)])
            self.assertNotIn(GrantWindow._meta.db_table, connection.introspection.table_names())
            self.user.refresh_from_db()
        finally:
            MigrationExecutor(connection).migrate(leaf)
        self.assertFalse(GrantWindow.objects.exists())
        self.assertEqual(self.resource(self.web, tokens["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, tokens["refresh_token"]).status_code, 400)
        self.issue()

    def test_key_rollover_overlap_and_emergency_retirement(self):
        first_flow, first = self.issue()
        new = private_key()
        with override_settings(
            OAUTH2_PROVIDER={
                **settings.OAUTH2_PROVIDER,
                "OIDC_RSA_PRIVATE_KEY": new,
                "OIDC_RSA_PRIVATE_KEYS_INACTIVE": [self.key],
            }
        ):
            keys = self.keys()
            self.assertEqual(len(keys["keys"]), 2)
            first_flow.verify_id(first["id_token"], keys)
            fresh_flow, fresh = self.issue()
            fresh_flow.verify_id(fresh["id_token"], keys)
            self.assertNotEqual(
                jwt.get_unverified_header(first["id_token"])["kid"],
                jwt.get_unverified_header(fresh["id_token"])["kid"],
            )
        with override_settings(
            OAUTH2_PROVIDER={**settings.OAUTH2_PROVIDER, "OIDC_RSA_PRIVATE_KEY": new}
        ):
            response = peer().get(self.endpoint("jwks_uri"), secure=True)
            self.assertIn("max-age=30", response["Cache-Control"])
            keys = response.json()
            self.assertEqual(len(keys["keys"]), 1)
            fresh_flow.verify_id(fresh["id_token"], keys)
            with self.assertRaises(KeyError):
                first_flow.verify_id(first["id_token"], keys)
            self.revoke(self.web, first["refresh_token"])
            self.assertEqual(self.resource(self.web, first["access_token"]).status_code, 401)
