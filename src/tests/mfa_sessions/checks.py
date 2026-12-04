"""Real Django/allauth endpoints on a disposable HTTPS origin and PostgreSQL database."""

import secrets
from datetime import timedelta
from time import monotonic, time
from unittest.mock import patch

from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import format_hotp_value, hotp_value
from allauth.usersessions.models import UserSession
from django.conf import settings
from django.contrib.auth.hashers import check_password, identify_hasher
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from domains.identity.models import StatusAction
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator
from tests.oidc_rp import peer
from tests.oidc_toolkit.fixtures import Fixture
from tests.test_public_accounts import delivered_code, parallel, verified

from .sessions import ROOT, FactorAdapter

TOTP = "account/authenticators/totp"
BACKUPS = "account/authenticators/recovery-codes"
KEYS = "account/authenticators/webauthn"


class AccountFixture(Fixture):
    def call(self, route, data=None, *, method="post", client=None):
        client = client or self.browser
        if method == "get":
            return client.get(ROOT + route, data or {}, secure=True)
        if settings.CSRF_COOKIE_NAME not in client.cookies:
            client.get("/accounts/login/", secure=True)
        return getattr(client, method)(
            ROOT + route,
            data or {},
            content_type="application/json",
            secure=True,
            headers={
                "Origin": settings.AUTH_ISSUER,
                "X-CSRFToken": client.cookies[settings.CSRF_COOKIE_NAME].value,
            },
        )

    def reauthenticate(self, client=None):
        self.assertEqual(
            self.call(
                "auth/reauthenticate", {"password": self.password}, client=client
            ).status_code,
            200,
        )

    def enroll_totp(self):
        self.reauthenticate()
        options = self.call(TOTP, method="get")
        self.assertEqual(options.status_code, 404)
        secret = options.json()["meta"]["secret"]
        code = format_hotp_value(hotp_value(secret, int(time()) // 30))
        self.assertEqual(self.call(TOTP, {"code": code}).status_code, 200)
        return secret

    def blocked_login(self):
        client = peer(csrf=True)
        response = self.call(
            "auth/login", {"email": self.user.email, "password": self.password}, client=client
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("_auth_user_id", client.session)
        return client


class RecoveryStorageGate(AccountFixture):
    def test_issued_backup_codes_have_one_way_storage(self):
        self.enroll_totp()
        issued = self.call(BACKUPS, method="get")
        self.assertEqual(issued.status_code, 200)
        self.assertGreater(len(issued.json()["data"]["unused_codes"]), 0)
        # Project only the presence of the documented representation, never its value.
        has_seed = Authenticator.objects.filter(
            user=self.user, type=Authenticator.Type.RECOVERY_CODES, data__has_key="seed"
        ).exists()
        self.assertFalse(
            has_seed,
            "The provider retains a regenerating recovery seed after issuance. DJ-06E requires one-way recovery-code verifiers.",
        )

        # Positive verification for a replacement using Django's maintained hashers.
        # A provider with another supported encoding needs its own published verifier.
        data = Authenticator.objects.get(
            user=self.user, type=Authenticator.Type.RECOVERY_CODES
        ).data
        values = [data]
        verifiers = []
        while values:
            item = values.pop()
            if isinstance(item, dict):
                values.extend(item.values())
            elif isinstance(item, list):
                values.extend(item)
            elif isinstance(item, str):
                try:
                    identify_hasher(item)
                except ValueError:
                    continue
                verifiers.append(item)
        for code in issued.json()["data"]["unused_codes"]:
            match = next((h for h in verifiers if check_password(code, h)), None)
            self.assertIsNotNone(match, "Each issued recovery code needs its own one-way verifier")
            verifiers.remove(match)


class FactorChecks(AccountFixture):
    def test_enrollment_display_and_removal_require_recent_proof(self):
        self.assertEqual(self.call(TOTP, method="get").status_code, 401)
        self.enroll_totp()
        self.assertNotIn(
            "unused_codes",
            next(
                r
                for r in self.call("account/authenticators", method="get").json()["data"]
                if r["type"] == "recovery_codes"
            ),
        )
        first = self.call(BACKUPS, method="get").json()["data"]
        self.assertEqual(len(first["unused_codes"]), 10)
        again = self.call(BACKUPS, method="get")
        self.assertNotIn("unused_codes", again.json().get("data", {}))
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=6)):
            self.assertEqual(self.call(TOTP, method="delete").status_code, 401)
            self.assertEqual(
                self.call("account/email", {"email": "change@example.test"}).status_code, 401
            )
        self.reauthenticate()
        self.assertEqual(self.call(TOTP, method="delete").status_code, 200)

    def test_totp_and_recovery_code_are_single_use(self):
        secret = self.enroll_totp()
        backup = self.call(BACKUPS, method="get").json()["data"]["unused_codes"][0]
        first, retry = self.blocked_login(), self.blocked_login()
        future = int(time()) + 31
        with patch("time.time", return_value=future):
            code = format_hotp_value(hotp_value(secret, future // 30))
            self.assertEqual(
                self.call("auth/2fa/authenticate", {"code": code}, client=first).status_code, 200
            )
            self.assertEqual(
                self.call("auth/2fa/authenticate", {"code": code}, client=retry).status_code, 400
            )
        self.assertEqual(
            self.call("auth/2fa/authenticate", {"code": backup}, client=retry).status_code, 200
        )
        another = self.blocked_login()
        self.assertEqual(
            self.call("auth/2fa/authenticate", {"code": backup}, client=another).status_code, 400
        )

    def test_factor_challenge_is_rate_limited(self):
        self.enroll_totp()
        errors = []
        for _ in range(7):
            response = self.call("auth/2fa/reauthenticate", {"code": "invalid-fixture-code"})
            self.assertEqual(response.status_code, 400)
            errors.extend(e["code"] for e in response.json()["errors"])
        self.assertIn("incorrect_code", errors)
        self.assertIn("too_many_login_attempts", errors)

    def test_last_sign_in_path_protected(self):
        self.enroll_totp()
        authenticator = Authenticator.objects.get(type=Authenticator.Type.TOTP, user=self.user)
        self.assertTrue(FactorAdapter().can_delete_authenticator(authenticator))
        authenticator.user.set_unusable_password()
        self.assertFalse(FactorAdapter().can_delete_authenticator(authenticator))


class SessionChecks(AccountFixture):
    def test_device_revocation_is_owner_scoped_and_independent_of_other_devices(self):
        _, first = self.issue()
        first_browser = self.browser
        self.browser = self.sign_in()
        _, second = self.issue(self.studio)
        devices = self.call("auth/sessions", method="get").json()["data"]
        self.assertEqual(len(devices), 2)
        self.assertTrue(all("session_key" not in d for d in devices))
        target = next(d["id"] for d in devices if not d["is_current"])
        self.assertEqual(
            self.call("auth/sessions", {"sessions": [target]}, method="delete").status_code, 401
        )
        self.reauthenticate()
        stranger, stranger_password = verified()
        foreign = peer(csrf=True)
        self.assertEqual(
            self.call(
                "auth/login",
                {"email": stranger.email, "password": stranger_password},
                client=foreign,
            ).status_code,
            200,
        )
        foreign_id = UserSession.objects.get(user=stranger).pk
        self.assertEqual(
            self.call("auth/sessions", {"sessions": [foreign_id]}, method="delete").status_code, 400
        )
        self.assertEqual(self.call("auth/session", method="get", client=foreign).status_code, 200)
        response = self.call("auth/sessions", {"sessions": [target]}, method="delete")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.call("auth/session", method="get", client=first_browser).status_code, 401
        )
        self.assertEqual(self.resource(self.web, first["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, first["refresh_token"]).status_code, 400)
        self.assertEqual(self.resource(self.studio, second["access_token"]).status_code, 200)

    def test_password_reset_and_disabled_account_deny_next_use(self):
        _, tokens = self.issue()
        reset = peer(csrf=True)
        self.assertEqual(
            self.call(
                "auth/password/request", {"email": self.user.email}, client=reset
            ).status_code,
            401,
        )
        self.password = secrets.token_urlsafe(24)
        self.assertEqual(
            self.call(
                "auth/password/reset",
                {"key": delivered_code(self.user.email), "password": self.password},
                client=reset,
            ).status_code,
            401,
        )
        self.assertEqual(self.resource(self.web, tokens["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, tokens["refresh_token"]).status_code, 400)
        self.assertEqual(self.call("auth/session", method="get").status_code, 401)
        self.browser = self.sign_in()
        _, new = self.issue()
        set_account_status(
            actor=status_operator(), user_id=self.user.pk, action=StatusAction.SUSPEND
        )
        self.assertEqual(self.resource(self.web, new["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, new["refresh_token"]).status_code, 400)
        self.assertEqual(self.call("auth/session", method="get").status_code, 401)

    def test_logout_all_and_concurrent_renewal(self):
        _, web = self.issue()
        prior = self.browser
        self.browser = self.sign_in()
        _, studio = self.issue(self.studio)
        route = "auth/sessions/end-all"
        self.assertEqual(self.call(route).status_code, 401)
        self.reauthenticate()
        self.assertEqual(self.browser.post(ROOT + route, {}, secure=True).status_code, 403)
        start = monotonic()

        def renew():
            return self.refresh(self.web, web["refresh_token"])

        ended, renewed = parallel(lambda: self.call(route), renew)
        self.assertEqual(ended.status_code, 200)
        self.assertIn(renewed.status_code, (200, 400))
        if renewed.status_code == 200:
            successor = renewed.json()
            self.assertEqual(self.resource(self.web, successor["access_token"]).status_code, 401)
            self.assertEqual(self.refresh(self.web, successor["refresh_token"]).status_code, 400)
        self.assertFalse(UserSession.objects.filter(user=self.user).exists())
        for rp, pair in ((self.web, web), (self.studio, studio)):
            self.assertEqual(self.resource(rp, pair["access_token"]).status_code, 401)
            self.assertEqual(self.refresh(rp, pair["refresh_token"]).status_code, 400)
        self.assertEqual(self.call("auth/session", method="get", client=prior).status_code, 401)
        elapsed = monotonic() - start
        self.assertLess(elapsed, 60)
        print(f"Logout-all and concurrent renewal settled in {elapsed:.3f}s.")

    def test_confirmed_oidc_global_logout_also_closes_other_devices(self):
        _, first = self.issue()
        other = self.sign_in()
        endpoint = self.endpoint("end_session_endpoint")
        params = self.logout_params(self.web, first)
        form = self.browser.get(endpoint, params, secure=True)
        self.assertEqual(self.submit(endpoint, form, {**params, "allow": True}).status_code, 302)
        self.assertEqual(self.call("auth/session", method="get", client=other).status_code, 401)
        self.assertFalse(UserSession.objects.filter(user=self.user).exists())

    def test_unbound_grants_after_migration_round_trip_require_a_new_authorization(self):
        _, tokens = self.issue()
        executor = MigrationExecutor(connection)
        leaf = executor.loader.graph.leaf_nodes("mfa_sessions")
        try:
            executor.migrate([("mfa_sessions", None)])
            self.user.refresh_from_db()
        finally:
            MigrationExecutor(connection).migrate(leaf)
        self.assertEqual(self.resource(self.web, tokens["access_token"]).status_code, 401)
        self.assertEqual(self.refresh(self.web, tokens["refresh_token"]).status_code, 400)
        self.issue()

    def test_browser_session_rotation_cookie_and_deadlines(self):
        client = peer(csrf=True)
        session = client.session
        session["fixture"] = True
        session.save()
        before = session.session_key
        self.assertEqual(
            self.call(
                "auth/login", {"email": self.user.email, "password": self.password}, client=client
            ).status_code,
            200,
        )
        self.assertNotEqual(before, client.session.session_key)
        old = peer(csrf=True)
        old.cookies[settings.SESSION_COOKIE_NAME] = before
        self.assertEqual(self.call("auth/session", method="get", client=old).status_code, 401)
        for name in (settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME):
            cookie = client.cookies[name]
            self.assertTrue(cookie["secure"] and cookie["httponly"])
            self.assertEqual(
                (cookie["domain"], cookie["path"], cookie["samesite"]), ("", "/", "Lax")
            )
        self.assertEqual(self.call("auth/session", method="get", client=client).status_code, 200)
        self.assertEqual(self.call("auth/session", method="get").status_code, 200)
        start = timezone.now()
        with patch("django.utils.timezone.now", return_value=start + timedelta(days=7, seconds=1)):
            self.assertEqual(
                self.call("auth/session", method="get", client=client).status_code, 401
            )
        for day in (6, 12, 18, 24, 29):
            with patch("django.utils.timezone.now", return_value=start + timedelta(days=day)):
                self.assertEqual(self.call("auth/session", method="get").status_code, 200)
        with patch("django.utils.timezone.now", return_value=start + timedelta(days=30, seconds=1)):
            self.assertEqual(self.call("auth/session", method="get").status_code, 401)
