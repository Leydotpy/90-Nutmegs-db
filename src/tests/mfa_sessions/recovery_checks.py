"""Qualification of ADR 0009 through allauth's browser account entry points."""

from datetime import timedelta
from time import time
from unittest.mock import patch

from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import format_hotp_value, hotp_value
from django.conf import settings
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.contrib.sessions.models import Session
from django.core import mail
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from tests.oidc_rp import peer
from tests.test_public_accounts import parallel, verified

from .checks import BACKUPS, AccountFixture
from .sessions import ROOT

HTML = "/accounts/2fa/recovery-codes/"
VERIFY = "auth/2fa/authenticate"


class RecoveryLifecycleChecks(AccountFixture):
    def factor(self):
        return Authenticator.objects.get(user=self.user, type=Authenticator.Type.RECOVERY_CODES)

    def assert_persisted_verifiers(self, codes):
        data = self.factor().data
        self.assertEqual(set(data), {"format", "verifiers"})
        self.assertEqual(data["format"], "django-verifiers-v1")
        verifiers = data["verifiers"]
        self.assertEqual(len(verifiers), len(codes))
        self.assertEqual(len(set(codes)), 10)
        salts = set()
        for code, verifier in zip(codes, verifiers, strict=True):
            hasher = identify_hasher(verifier)
            salts.add(hasher.decode(verifier)["salt"])
            self.assertTrue(check_password(code, verifier))
        self.assertEqual(len(salts), len(codes))

    def test_one_display_shared_between_html_json_and_download(self):
        other = self.sign_in()
        self.reauthenticate(other)
        self.enroll_totp()
        self.browser.head(HTML, secure=True)
        self.call("account/authenticators", method="get")
        self.assertIsNone(self.factor().data["verifiers"])
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=6)):
            self.assertEqual(self.call(BACKUPS, method="get").status_code, 401)
        self.assertIsNone(self.factor().data["verifiers"])

        html, api = parallel(
            lambda: other.get(HTML, secure=True), lambda: self.call(BACKUPS, method="get")
        )
        self.assertEqual((html.status_code, api.status_code), (200, 200))
        self.assertIn("no-store", html.headers["Cache-Control"])
        self.assertIn("no-store", api.headers["Cache-Control"])
        html_codes = (
            html.context_data["unused_codes"] if html.context_data["can_view_codes"] else []
        )
        api_codes = api.json()["data"].get("unused_codes", [])
        self.assertNotEqual(bool(html_codes), bool(api_codes))
        self.assert_persisted_verifiers(html_codes or api_codes)
        self.assertEqual(self.browser.get(HTML + "download/", secure=True).status_code, 403)
        summary = self.call(BACKUPS, method="get").json()["data"]
        self.assertNotIn("unused_codes", summary)
        self.assertEqual((summary["total_code_count"], summary["unused_code_count"]), (10, 10))

    def test_html_rotation_redirects_to_a_single_download(self):
        self.enroll_totp()
        self.call(BACKUPS, method="get")
        response = self.browser.post(
            HTML + "generate/",
            secure=True,
            headers={
                "Origin": settings.AUTH_ISSUER,
                "X-CSRFToken": self.browser.cookies[settings.CSRF_COOKIE_NAME].value,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, HTML)
        self.assertIsNone(self.factor().data["verifiers"])
        first = self.browser.get(HTML + "download/", secure=True)
        self.assertEqual(first.status_code, 200)
        self.assertIn("no-store", first.headers["Cache-Control"])
        self.assertIn("attachment", first.headers["Content-Disposition"])
        codes = [line for line in first.content.decode().splitlines() if line.isdecimal()]
        self.assert_persisted_verifiers(codes)
        self.assertEqual(self.browser.get(HTML + "download/", secure=True).status_code, 403)
        self.assertNotIn("unused_codes", self.call(BACKUPS, method="get").json()["data"])

    def test_costly_hashes_run_outside_database_transactions(self):
        self.enroll_totp()

        def encode(code):
            self.assertFalse(connection.in_atomic_block)
            return make_password(code)

        def verify(code, encoded):
            self.assertFalse(connection.in_atomic_block)
            return check_password(code, encoded)

        module = "allauth.mfa.recovery_codes.internal.auth"
        with patch(module + ".make_password", side_effect=encode) as hashes:
            self.assertEqual(self.call(BACKUPS, method="get").status_code, 200)
            issued = self.call(BACKUPS).json()["data"]["unused_codes"]
            self.assertEqual(hashes.call_count, 20)
        client = self.blocked_login()
        with patch(module + ".check_password", side_effect=verify) as checks:
            self.assertEqual(self.call(VERIFY, {"code": issued[0]}, client=client).status_code, 200)
            self.assertEqual(checks.call_count, 1)

    def test_failed_rotation_preserves_the_current_set_and_can_be_retried(self):
        self.enroll_totp()
        old = self.call(BACKUPS, method="get").json()["data"]["unused_codes"]
        stored = self.factor().data
        with patch(
            "allauth.mfa.recovery_codes.internal.auth.make_password",
            side_effect=RuntimeError("hasher unavailable"),
        ):
            with self.assertRaisesMessage(RuntimeError, "hasher unavailable"):
                self.call(BACKUPS)
        self.assertTrue(self.factor().data == stored)
        client = self.blocked_login()
        self.assertEqual(self.call(VERIFY, {"code": old[0]}, client=client).status_code, 200)
        new = self.call(BACKUPS)
        self.assertEqual(new.status_code, 200)
        self.assert_persisted_verifiers(new.json()["data"]["unused_codes"])

    def test_rotation_racing_redemption_cannot_restore_an_old_code(self):
        self.enroll_totp()
        old = self.call(BACKUPS, method="get").json()["data"]["unused_codes"]
        client = self.blocked_login()
        rotated, used = parallel(
            lambda: self.call(BACKUPS),
            lambda: self.call(VERIFY, {"code": old[0]}, client=client),
        )
        self.assertEqual(rotated.status_code, 200)
        self.assertIn(used.status_code, (200, 400))
        current = rotated.json()["data"]["unused_codes"]
        other = self.blocked_login()
        self.assertEqual(self.call(VERIFY, {"code": old[1]}, client=other).status_code, 400)
        self.assertEqual(self.call(VERIFY, {"code": current[0]}, client=other).status_code, 200)

    def test_only_one_parallel_redemption_succeeds(self):
        self.enroll_totp()
        code = self.call(BACKUPS, method="get").json()["data"]["unused_codes"][0]
        first, second = self.blocked_login(), self.blocked_login()
        responses = parallel(
            lambda: self.call(VERIFY, {"code": code}, client=first),
            lambda: self.call(VERIFY, {"code": code}, client=second),
        )
        self.assertEqual(sorted(reply.status_code for reply in responses), [200, 400])
        self.assertEqual(sum("_auth_user_id" in c.session for c in (first, second)), 1)
        self.assertEqual(self.factor().data["verifiers"].count(None), 1)
        self.assertEqual(self.call(BACKUPS, method="get").json()["data"]["unused_code_count"], 9)

    def test_rotation_requires_independent_recent_proof_and_retires_old_codes(self):
        self.enroll_totp()
        original = self.call(BACKUPS, method="get").json()["data"]["unused_codes"]
        recovered = self.blocked_login()
        self.assertEqual(
            self.call(VERIFY, {"code": original[0]}, client=recovered).status_code, 200
        )
        self.assertEqual(
            self.call(
                "auth/2fa/reauthenticate", {"code": original[1]}, client=recovered
            ).status_code,
            200,
        )
        self.assertEqual(self.call(BACKUPS, client=recovered).status_code, 401)
        self.assertEqual(self.browser.post(ROOT + BACKUPS, {}, secure=True).status_code, 403)
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=6)):
            self.assertEqual(self.call(BACKUPS).status_code, 401)
        self.assertEqual(self.factor().data["verifiers"].count(None), 2)

        self.reauthenticate(recovered)
        issued = self.call(BACKUPS, client=recovered)
        self.assertEqual(issued.status_code, 200)
        self.assertIn("no-store", issued.headers["Cache-Control"])
        current = issued.json()["data"]["unused_codes"]
        self.assertTrue(set(original).isdisjoint(current))
        self.assert_persisted_verifiers(current)
        retry = self.blocked_login()
        self.assertEqual(self.call(VERIFY, {"code": original[2]}, client=retry).status_code, 400)
        self.assertEqual(self.call(VERIFY, {"code": current[2]}, client=retry).status_code, 200)
        self.assertNotIn("unused_codes", self.call(BACKUPS, method="get").json()["data"])

    def test_failed_recovery_is_limited_and_credentials_stay_out_of_logs_mail_and_sessions(self):
        self.enroll_totp()
        with self.assertLogs("config.http", level="INFO") as records:
            result = self.call(BACKUPS)
            self.assertEqual(result.status_code, 200)
            codes = result.json()["data"]["unused_codes"]
            encoded = self.factor().data["verifiers"]
            wrong = codes[0][:-1] + str((int(codes[0][-1]) + 1) % 10)
            attempts = []
            for _ in range(7):
                response = self.call("auth/2fa/reauthenticate", {"code": wrong})
                self.assertEqual(response.status_code, 400)
                attempts.extend(e["code"] for e in response.json()["errors"])
        self.assertIn("incorrect_code", attempts)
        self.assertIn("too_many_login_attempts", attempts)
        self.assertEqual(self.factor().data["verifiers"].count(None), 0)
        surfaces = [*records.output, *(m.message().as_string() for m in mail.outbox)]
        surfaces.extend(str(s.get_decoded()) for s in Session.objects.all())
        self.assertFalse(
            any(value in text for text in surfaces for value in [*codes, *encoded, wrong])
        )


class RecoveryMigrationChecks(AccountFixture):
    def test_upgrade_reissue_and_rollback_retire_sets_sessions_and_grants(self):
        executor = MigrationExecutor(connection)
        leaf = executor.loader.graph.leaf_nodes("mfa_sessions")
        earlier = [("mfa_sessions", "0001_initial")]
        executor.migrate(earlier)
        try:
            unaffected, password = verified()
            other = peer(csrf=True)
            self.assertEqual(
                self.call(
                    "auth/login", {"email": unaffected.email, "password": password}, client=other
                ).status_code,
                200,
            )
            secret = self.enroll_totp()
            row = Authenticator.objects.get(user=self.user, type=Authenticator.Type.RECOVERY_CODES)
            row.data = {"seed": "retired", "used_mask": 0}
            row.save(update_fields=["data"])
            # The patched reader cannot display a legacy set, even with recent proof.
            self.assertNotIn("unused_codes", self.call(BACKUPS, method="get").json()["data"])
            _, prior = self.issue()
            MigrationExecutor(connection).migrate(leaf)
            self.assertFalse(Authenticator.objects.filter(pk=row.pk).exists())
            self.assertEqual(self.resource(self.web, prior["access_token"]).status_code, 401)
            self.assertEqual(self.refresh(self.web, prior["refresh_token"]).status_code, 400)
            self.assertEqual(self.call("auth/session", method="get").status_code, 401)

            self.browser = self.blocked_login()
            future = int(time()) + 31
            with patch("time.time", return_value=future):
                proof = format_hotp_value(hotp_value(secret, future // 30))
                self.assertEqual(self.call(VERIFY, {"code": proof}).status_code, 200)
            self.assertEqual(self.call(BACKUPS).status_code, 401)
            self.reauthenticate()
            fresh = self.call(BACKUPS).json()["data"]["unused_codes"]
            _, active = self.issue()

            MigrationExecutor(connection).migrate(earlier)
            self.assertTrue(
                Authenticator.objects.filter(user=self.user, type=Authenticator.Type.TOTP).exists()
            )
            self.assertFalse(
                Authenticator.objects.filter(
                    user=self.user, type=Authenticator.Type.RECOVERY_CODES
                ).exists()
            )
            self.assertEqual(self.resource(self.web, active["access_token"]).status_code, 401)
            self.assertEqual(self.refresh(self.web, active["refresh_token"]).status_code, 400)
            self.assertEqual(self.call("auth/session", method="get").status_code, 401)
            self.assertEqual(self.call("auth/session", method="get", client=other).status_code, 200)
            retry = self.blocked_login()
            self.assertEqual(self.call(VERIFY, {"code": fresh[0]}, client=retry).status_code, 400)
        finally:
            MigrationExecutor(connection).migrate(leaf)
