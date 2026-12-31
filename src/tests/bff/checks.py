import json
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, time
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import format_hotp_value, hotp_value
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, override_settings
from django.utils import timezone
from oauth2_provider.models import get_refresh_token_model

from domains.identity.models import User
from tests.mfa_sessions.checks import AccountFixture
from tests.test_public_accounts import parallel, verified

from .application import Application
from .client import ConfidentialClient, Issuer, IssuerUnavailable
from .models import GuestReference
from .server import HOSTS, LocalTLS


class Harness(AccountFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        directory = cls.enterClassContext(TemporaryDirectory())
        cls.tls = LocalTLS(Path(directory))
        origin = cls.tls.origin(HOSTS[0])
        clients = {
            k: {**v, "resource": origin + urlsplit(v["resource"]).path}
            for k, v in settings.ISSUER_CLIENTS.items()
        }
        cls.enterClassContext(
            override_settings(
                AUTH_ISSUER=origin,
                ALLOWED_HOSTS=HOSTS,
                ISSUER_CLIENTS=clients,
                OAUTH2_PROVIDER={**settings.OAUTH2_PROVIDER, "OIDC_ISS_ENDPOINT": origin},
            )
        )
        cls.tls.start()
        cls.addClassCleanup(cls.tls.stop)
        cls.issuer = Issuer(origin, cls.tls.cert)
        cls.addClassCleanup(cls.issuer.pool.close)

    def rp_factory(self, product):
        return ConfidentialClient(product, self.tls.origin(product + ".example.test"), self.issuer)

    def setUp(self):
        super().setUp()
        self.apps = {rp.origin: Application(rp) for rp in [self.web, self.studio, self.admin]}
        self.enterContext(override_settings(BFF_HOSTS=self.apps))
        self.browsers = {
            rp.id: Client(HTTP_HOST=urlsplit(rp.origin).netloc)
            for rp in [self.web, self.studio, self.admin]
        }

    def get(self, rp, path):
        return self.browsers[rp.id].get(path, secure=True)

    def post(self, rp, path, csrf, data=None, **headers):
        return self.browsers[rp.id].post(
            path,
            data or {},
            secure=True,
            headers={"Origin": rp.origin, "X-CSRF-Token": csrf, **headers},
        )

    def before_callback(self, rp, return_to=None):
        guest = self.get(rp, "/auth/session")
        start = self.post(
            rp, "/auth/sign-in", guest.json()["csrf"], {"return_to": return_to or rp.landing}
        )
        self.assertEqual(start.status_code, 303)
        form = self.browser.get(start["Location"], secure=True)
        if form.status_code != 200:
            return form
        return self.submit(self.endpoint("authorization_endpoint"), form, {"allow": "Authorize"})

    def enter(self, rp):
        consent = self.before_callback(rp)
        self.assertEqual(consent.status_code, 302)
        accepted = self.get(rp, consent["Location"])
        self.assertEqual((accepted.status_code, accepted.get("Location")), (303, rp.landing))
        summary = self.get(rp, "/auth/session")
        self.assertEqual(summary.json()["sub"], str(self.user.pk))
        return summary.json()["csrf"]

    def stored(self, rp):
        key = self.browsers[rp.id].cookies[rp.cookie].value
        return self.apps[rp.origin].vault[key]

    def prove_staff(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        # Enrol in the preceding TOTP step to avoid reusing enrolment's one-time value.
        previous = time() - 31
        with (
            patch("time.time", return_value=previous),
            patch("tests.mfa_sessions.checks.time", return_value=previous),
        ):
            secret = self.enroll_totp()
        value = format_hotp_value(hotp_value(secret, int(time()) // 30))
        self.assertEqual(self.call("auth/2fa/reauthenticate", {"code": value}).status_code, 200)


class ContractChecks(Harness):
    def test_three_registrations_same_subject_staff_proof_and_no_admin_resource(self):
        self.enter(self.web)
        self.enter(self.studio)
        self.assertEqual(self.before_callback(self.admin).status_code, 403)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.reauthenticate()
        self.assertEqual(
            self.before_callback(self.admin).json()["error"], "mfa_reauthentication_required"
        )
        self.prove_staff()
        self.enter(self.admin)
        self.assertEqual(User.objects.filter(pk=self.user.pk).count(), 1)
        admin = self.stored(self.admin)
        self.assertLessEqual(admin.expires, time() + 300)
        self.assertEqual(self.get(self.admin, "/api/proof").status_code, 403)
        self.assertEqual(self.get(self.web, "/api/proof").status_code, 200)
        self.assertEqual(self.get(self.studio, "/api/proof").status_code, 200)
        self.user.is_staff = False
        self.user.save(update_fields=["is_staff"])
        self.assertEqual(self.get(self.admin, "/auth/session").status_code, 401)
        self.assertEqual(self.get(self.web, "/api/proof").status_code, 200)

    def test_stale_factor_proof_never_opens_admin(self):
        self.prove_staff()
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=6)):
            self.assertEqual(
                self.before_callback(self.admin).json()["error"], "mfa_reauthentication_required"
            )

    def test_cookie_state_origin_pkce_nonce_callback_and_intended_path(self):
        guest = self.get(self.web, "/auth/session").json()
        csrf = guest["csrf"]
        for target in (
            "https://elsewhere.example/",
            "//studio.example.test/",
            "/%2foutside",
            "/a\\b",
            "/library?next=x",
        ):
            self.assertEqual(
                self.post(self.web, "/auth/sign-in", csrf, {"return_to": target}).status_code, 400
            )
        self.assertEqual(self.post(self.web, "/auth/sign-in", "", {}).status_code, 403)
        self.assertEqual(
            self.post(self.web, "/auth/sign-in", csrf, Origin=self.studio.origin).status_code, 403
        )
        response = self.before_callback(self.web)
        location = response["Location"]
        query = parse_qs(urlsplit(location).query)
        old = self.stored(self.web)
        transaction = old.pending[query["state"][0]][0]
        self.assertEqual(transaction.parameters()["code_challenge_method"], "S256")
        self.get(self.studio, "/auth/session")
        self.assertEqual(self.get(self.studio, location).status_code, 400)
        self.assertEqual(self.get(self.web, location + "&state=duplicate").status_code, 400)
        self.assertEqual(
            self.get(self.web, location.replace(query["state"][0], "wrong")).status_code, 400
        )
        transaction.verifier = transaction.client.create_code_verifier(64)
        self.assertEqual(self.get(self.web, location).json()["error"], "invalid_grant")
        self.assertEqual(self.get(self.web, location).json()["error"], "invalid_callback")
        response = self.before_callback(self.web)
        state = parse_qs(urlsplit(response["Location"]).query)["state"][0]
        old.pending[state][0].nonce = "unexpected-in-this-transaction"
        self.assertEqual(
            self.get(self.web, response["Location"]).json()["error"], "identity_rejected"
        )
        response = self.before_callback(self.web)
        self.assertEqual(self.get(self.web, response["Location"]).status_code, 303)
        old_cookie = old.key
        self.assertNotEqual(self.stored(self.web).key, old_cookie)
        self.assertNotIn(old_cookie, self.apps[self.web.origin].vault)
        self.assertEqual(self.get(self.web, response["Location"]).status_code, 400)
        foreign = self.browsers[self.studio.id]
        foreign.cookies[self.studio.cookie] = self.stored(self.web).key
        self.assertEqual(self.get(self.studio, "/api/proof").status_code, 401)

    def test_concurrent_renewal_uses_one_new_generation(self):
        csrf = self.enter(self.web)
        session = self.stored(self.web)
        old_refresh = session.refresh
        expected = get_refresh_token_model().objects.count() + 1
        session.renew_at = 0
        statuses = parallel(
            *[lambda: self.post(self.web, "/auth/refresh", csrf).status_code for _ in range(4)]
        )
        self.assertEqual(statuses, [200] * 4)
        self.assertNotEqual(session.refresh, old_refresh)
        self.assertEqual(get_refresh_token_model().objects.count(), expected)
        self.assertEqual(self.get(self.web, "/api/proof").status_code, 200)

    def test_ambiguous_refresh_never_resubmits_spent_credential(self):
        csrf = self.enter(self.studio)
        session = self.stored(self.studio)
        session.renew_at = 0
        original = self.studio.post
        exchanged = []

        def lose_token_response(endpoint, data):
            response = original(endpoint, data)
            if data.get("grant_type") == "refresh_token":
                self.assertEqual(response.status, 200)
                exchanged.append(response.json()["access_token"])
                raise IssuerUnavailable
            return response

        with patch.object(self.studio, "post", side_effect=lose_token_response):
            self.assertEqual(self.post(self.studio, "/auth/refresh", csrf).status_code, 503)
            self.assertEqual(self.post(self.studio, "/auth/refresh", csrf).status_code, 401)
        self.assertEqual(len(exchanged), 1)
        self.assertEqual(self.resource(self.studio, exchanged[0]).status_code, 401)

    def test_local_global_logout_and_revocation_at_next_use(self):
        before = self.enter(self.web)
        other = self.enter(self.studio)
        old = self.stored(self.web).access
        self.assertEqual(self.post(self.web, "/auth/logout", "").status_code, 403)
        self.assertEqual(self.post(self.web, "/auth/logout", before).json(), {"signed_out": True})
        self.assertEqual(self.resource(self.web, old).status_code, 401)
        self.assertEqual(self.get(self.studio, "/api/proof").status_code, 200)
        self.enter(self.web)
        other_access = self.stored(self.web).access
        prompt = self.post(self.studio, "/auth/logout/global", other)
        self.assertEqual(prompt.status_code, 303)
        fields = parse_qs(urlsplit(prompt["Location"]).query)
        self.assertEqual(set(fields), {"client_id", "post_logout_redirect_uri", "state"})
        self.assertEqual(self.get(self.studio, "/signed-out?state=unrelated").status_code, 400)
        confirm = self.browser.get(prompt["Location"], secure=True)
        self.assertEqual(confirm.status_code, 200)
        start = monotonic()
        end = self.submit(self.endpoint("end_session_endpoint"), confirm, {"allow": "Logout"})
        self.assertEqual(end.status_code, 302)
        self.assertEqual(self.get(self.studio, end["Location"]).json(), {"signed_out": True})
        self.assertEqual(self.get(self.web, "/api/proof").status_code, 401)
        self.assertEqual(self.resource(self.web, other_access).status_code, 401)
        self.assertNotIn("_auth_user_id", self.browser.session)
        elapsed = monotonic() - start
        self.assertLess(elapsed, 60)
        print(f"Listener denied next protected use after Studio global logout in {elapsed:.3f}s")

    def test_guest_reference_verified_binding_repeat_and_conflict(self):
        self.get(self.web, "/auth/session")
        ref = self.stored(self.web).guest
        self.assertIsNotNone(ref)
        self.enter(self.web)
        stored = self.stored(self.web)
        record = GuestReference.objects.get(digest=sha256(ref.encode()).hexdigest())
        self.assertEqual(record.owner_id, self.user.pk)
        path = urlsplit(self.web.resource).path

        def claim(data):
            return self.web.bearer(path, stored.access, data)

        self.assertEqual(claim({"guest_reference": ref}).json(), {"binding": "accepted"})
        self.assertEqual(claim({"guest_reference": ref, "owner": str(self.user.pk)}).status, 400)
        self.assertEqual(claim({"guest_reference": "unissued"}).status, 403)
        self.enter(self.studio)
        self.assertIn(
            self.studio.bearer(
                path, self.stored(self.studio).access, {"guest_reference": ref}
            ).status,
            (401, 403),
        )
        self.user, self.password = verified()
        self.browser = self.sign_in()
        self.browsers[self.web.id] = Client(HTTP_HOST=urlsplit(self.web.origin).netloc)
        self.enter(self.web)
        self.assertEqual(
            self.web.bearer(path, self.stored(self.web).access, {"guest_reference": ref}).status,
            403,
        )
        record.refresh_from_db()
        self.assertNotEqual(record.owner_id, self.user.pk)

    def test_duplicate_callback_rotates_once_without_clearing_the_winning_cookie(self):
        response = self.before_callback(self.web)
        location = response["Location"]
        old = self.stored(self.web)

        def callback():
            browser = Client(HTTP_HOST=urlsplit(self.web.origin).netloc)
            browser.cookies[self.web.cookie] = old.key
            return browser.get(location, secure=True)

        outcomes = parallel(callback, callback)
        self.assertEqual(sum(r.status_code == 303 for r in outcomes), 1)
        loser = next(r for r in outcomes if r.status_code != 303)
        self.assertIn(loser.status_code, {400, 401})
        self.assertNotIn(self.web.cookie, loser.cookies)
        self.assertEqual(len(self.apps[self.web.origin].vault), 1)
        self.assertEqual(GuestReference.objects.filter(owner=self.user).count(), 1)

    def test_admin_factor_revocation_and_wrong_resource_deny_next_use(self):
        self.prove_staff()
        self.enter(self.admin)
        self.enter(self.studio)
        admin = self.stored(self.admin)
        refresh = admin.refresh
        self.assertIn(
            self.resource(self.web, self.stored(self.studio).access).status_code, (401, 403)
        )
        self.assertIn(self.resource(self.web, admin.access).status_code, (401, 403))
        Authenticator.objects.filter(user=self.user, type="totp").delete()
        self.assertEqual(self.refresh(self.admin, refresh).status, 400)
        self.assertEqual(self.get(self.admin, "/auth/session").status_code, 401)
        self.assertEqual(self.get(self.studio, "/api/proof").status_code, 200)

    def test_expired_or_wrong_issuer_transaction_and_idle_session(self):
        callback = self.before_callback(self.studio)["Location"]
        session = self.stored(self.studio)
        state = parse_qs(urlsplit(callback).query)["state"][0]
        tx, dest, _ = session.pending[state]
        session.pending[state] = (tx, dest, time() - 1)
        self.assertEqual(self.get(self.studio, callback).json()["error"], "invalid_callback")
        callback = self.before_callback(self.studio)["Location"]
        path = urlsplit(callback)
        params = {k: v[0] for k, v in parse_qs(path.query).items()}
        params["iss"] = self.web.origin
        self.assertEqual(
            self.get(self.studio, path.path + "?" + urlencode(params)).status_code, 400
        )
        self.enter(self.studio)
        auth = self.stored(self.studio)
        auth.idle_until = time() - 1
        self.assertEqual(self.get(self.studio, "/api/proof").status_code, 401)
        self.assertNotIn(auth.key, self.apps[self.studio.origin].vault)

    def test_versioned_frontend_examples_match_the_wire(self):
        root = Path(__file__).resolve().parents[3]
        examples = json.loads((root / "contracts/bff/v1/examples.json").read_text())

        def matches(name, response, fields=None):
            case = examples[name]
            self.assertEqual(response.status_code, case["status"])
            expected = {k: (fields or {}).get(v, v) for k, v in case["response"].items()}
            self.assertEqual(response.json(), expected)
            self.assertEqual(response["Cache-Control"], "no-store")

        anon = self.get(self.web, examples["anonymous"]["path"])
        csrf = anon.json()["csrf"]
        matches("anonymous", anon, {"{csrf}": csrf})
        self.enter(self.web)
        session = self.stored(self.web)
        matches(
            "authenticated",
            self.get(self.web, examples["authenticated"]["path"]),
            {"{csrf}": session.csrf, "{subject}": str(self.user.pk)},
        )
        matches(
            "proof", self.get(self.web, examples["proof"]["path"]), {"{subject}": str(self.user.pk)}
        )
        matches("local_logout", self.post(self.web, examples["local_logout"]["path"], session.csrf))

    def test_failed_local_revocation_denies_use_until_a_safe_retry(self):
        csrf = self.enter(self.web)
        token = self.stored(self.web).access
        with patch.object(self.web, "revoke", side_effect=IssuerUnavailable):
            self.assertEqual(self.post(self.web, "/auth/logout", csrf).status_code, 503)
            self.assertEqual(self.get(self.web, "/api/proof").status_code, 401)
        self.assertEqual(self.post(self.web, "/auth/logout", csrf).json(), {"signed_out": True})
        self.assertEqual(self.resource(self.web, token).status_code, 401)

    def test_qualification_rollback_discards_private_bindings_and_retires_admin_proof(self):
        self.prove_staff()
        self.enter(self.admin)
        self.enter(self.web)
        credential = self.stored(self.admin).access
        self.assertEqual(GuestReference.objects.filter(owner=self.user).count(), 1)
        MigrationExecutor(connection).migrate([("bff", None)])
        try:
            names = set(connection.introspection.table_names())
            self.assertTrue(names.isdisjoint({"bff_adminproof", "bff_guestreference"}))
            self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes("bff"))
        self.assertEqual(GuestReference.objects.count(), 0)
        self.assertEqual(self.admin.bearer("/userinfo/", credential).status, 401)
        self.assertEqual(self.get(self.web, "/api/proof").status_code, 200)
