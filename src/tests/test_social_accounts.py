import os
import secrets
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialApp, SocialToken
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.contrib import admin
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction
from django.test import Client, TransactionTestCase, override_settings

from config.social import registrations
from domains.identity.models import StatusAction, User
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator
from tests.social_provider_fixture import ProviderFixture
from tests.test_public_accounts import (
    ROOT,
    browser,
    delivered_code,
    mailbox,
    parallel,
    post,
    verified,
)


class SocialAccountTests(TransactionTestCase):
    def setUp(self):
        self.upstream = ProviderFixture()
        self.enterContext(override_settings(SOCIAL_REGISTRATIONS=self.upstream.registrations))
        self.enterContext(
            patch("requests.adapters.HTTPAdapter.send", side_effect=self.upstream.send)
        )

    def start(self, c, provider="google", process="login"):
        response = c.post(f"/accounts/{provider}/login/?process={process}")
        self.assertEqual(response.status_code, 302)
        return {k: v[0] for k, v in parse_qs(urlsplit(response.url).query).items()}

    def callback(self, c, provider, params, code=None, error=None):
        fields = {"state": params["state"]}
        fields.update({"error": error} if error else {"code": code})
        if provider == "google":
            return c.get("/accounts/google/login/callback/", fields)
        cross_site = Client(enforce_csrf_checks=True, HTTP_HOST="localhost:8010")
        first = cross_site.post(
            "/accounts/apple/login/callback/", fields, HTTP_ORIGIN="https://appleid.apple.com"
        )
        self.assertEqual(first.status_code, 303)
        self.assertNotIn("id_token", first.url)
        return c.get(first.url)

    def complete(self, c, provider="google", process="login", **claims):
        params = self.start(c, provider, process)
        code = self.upstream.issue(params, provider, claims)
        return self.callback(c, provider, params, code)

    def local_login(self, user, password, *, reauth=True):
        c = browser()
        self.assertEqual(
            post(c, "auth/login", email=user.email, password=password).status_code, 200
        )
        if reauth:
            self.assertEqual(post(c, "auth/reauthenticate", password=password).status_code, 200)
        return c

    def test_google_new_and_repeat_signin_uses_subject_and_minimizes_claims(self):
        email, subject = mailbox(), secrets.token_urlsafe(18)
        first = browser()
        params = self.start(first)
        self.assertEqual(set(params["scope"].split()), {"openid", "email"})
        self.assertEqual(params["code_challenge_method"], "S256")
        self.assertEqual(
            params["redirect_uri"], "http://localhost:8010/accounts/google/login/callback/"
        )
        old_session = first.session.session_key
        upstream = self.upstream.issue(
            params,
            "google",
            {
                "sub": subject,
                "email": email.upper(),
                "email_verified": True,
                "picture": "private-claim",
                "name": "private-name",
            },
        )
        result = self.callback(first, "google", params, upstream)
        self.assertEqual(result.status_code, 302)
        user = User.objects.get(email=email)
        self.assertEqual(first.session["_auth_user_id"], str(user.pk))
        self.assertNotEqual(first.session.session_key, old_session)
        self.assertFalse(user.has_usable_password())
        self.assertTrue(EmailAddress.objects.get(user=user, primary=True).verified)
        link = SocialAccount.objects.get(provider="google", uid=subject, user=user)
        self.assertEqual(link.extra_data, {})
        self.assertFalse(SocialToken.objects.exists())
        second = browser()
        self.assertEqual(
            self.complete(second, sub=subject, email=mailbox(), email_verified=False).status_code,
            302,
        )
        self.assertEqual(second.session["_auth_user_id"], str(user.pk))
        self.assertEqual(User.objects.count(), 1)
        user.refresh_from_db()
        self.assertEqual(user.email, email)
        public = str(dict(second.session)) + str(dict(result.headers)) + result.content.decode()
        for value in [*self.upstream.tokens, "private-name", "private-claim"]:
            self.assertNotIn(value, public)
        self.assertTrue(all(timeout == 5 for _, _, timeout in self.upstream.requests))

    def test_apple_relay_and_repeat_without_email(self):
        c = browser()
        params = self.start(c, "apple")
        self.assertEqual(
            (params["response_mode"], params["response_type"], params["scope"]),
            ("form_post", "code", "email"),
        )
        self.assertEqual(
            params["redirect_uri"], "http://localhost:8010/accounts/apple/login/callback/"
        )
        address = secrets.token_hex(6) + "@privaterelay.appleid.com"
        key = self.upstream.issue(
            params, "apple", {"sub": "apple-subject", "email": address, "email_verified": "true"}
        )
        self.assertEqual(self.callback(c, "apple", params, key).status_code, 302)
        created = User.objects.get(email=address)
        self.assertTrue(EmailAddress.objects.get(user=created).verified)
        another = browser()
        self.assertEqual(self.complete(another, "apple", sub="apple-subject").status_code, 302)
        self.assertEqual(another.session["_auth_user_id"], str(created.pk))
        self.assertFalse(created.is_staff)

    def test_missing_unverified_and_colliding_email_share_recovery_instructions(self):
        existing, _ = verified()
        fresh = mailbox()
        for provider, claim in (
            ("apple", {}),
            ("google", {"email": fresh, "email_verified": False}),
            ("apple", {"email": fresh, "email_verified": "false"}),
            ("google", {"email": existing.email.upper(), "email_verified": True}),
        ):
            c = browser()
            reply = self.complete(c, provider, **claim)
            self.assertContains(reply, "Verify your local account", status_code=409)
            self.assertNotIn("_auth_user_id", c.session)
            self.assertNotIn("socialaccount_sociallogin", c.session)
        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(SocialAccount.objects.exists())

    def test_provider_namespace_separates_identical_subjects_and_reused_emails(self):
        a, b = browser(), browser()
        e = mailbox()
        self.complete(a, sub="shared", email=e, email_verified=True)
        reply = self.complete(b, "apple", sub="shared", email=e, email_verified=True)
        self.assertEqual(reply.status_code, 409)
        self.complete(b, "apple", sub="shared", email=mailbox(), email_verified=True)
        self.assertNotEqual(a.session["_auth_user_id"], b.session["_auth_user_id"])
        self.assertEqual(SocialAccount.objects.filter(uid="shared").count(), 2)

    def test_explicit_link_requires_password_at_start_and_at_callback(self):
        user, password = verified()
        c = self.local_login(user, password, reauth=False)
        self.assertEqual(c.post("/accounts/google/login/?process=connect").status_code, 403)
        self.assertEqual(post(c, "auth/reauthenticate", password=password).status_code, 200)
        params = self.start(c, process="connect")
        code = self.upstream.issue(params, "google", {"sub": "to-link"})
        s = c.session
        auth = s["account_authentication_methods"]
        auth[-1]["at"] -= 360
        s["account_authentication_methods"] = auth
        s.save()
        self.assertEqual(self.callback(c, "google", params, code).status_code, 403)
        self.assertFalse(SocialAccount.objects.exists())
        post(c, "auth/reauthenticate", password=password)
        original = c.session.session_key
        self.assertEqual(self.complete(c, process="connect", sub="to-link").status_code, 302)
        self.assertNotEqual(c.session.session_key, original)
        self.assertEqual(SocialAccount.objects.get().user, user)
        self.assertEqual(EmailAddress.objects.get(user=user).email, user.email)
        self.assertContains(c.get("/accounts/3rdparty/"), "Remove Google")

    def test_existing_link_cannot_transfer_even_with_a_verified_email_match(self):
        owner, pw1 = verified()
        other, pw2 = verified()
        c = self.local_login(owner, pw1)
        self.complete(c, process="connect", sub="claimed", email=other.email, email_verified=True)
        another = self.local_login(other, pw2)
        self.assertEqual(
            self.complete(
                another, process="connect", sub="claimed", email=other.email, email_verified=True
            ).status_code,
            409,
        )
        row = SocialAccount.objects.get(uid="claimed")
        self.assertEqual(row.user, owner)
        self.assertEqual(another.post("/accounts/3rdparty/", {"account": row.pk}).status_code, 404)
        self.assertEqual(another.session["_auth_user_id"], str(other.pk))

    def test_simultaneous_claims_have_one_owner(self):
        accounts = [verified(), verified()]
        clients = [self.local_login(u, p) for u, p in accounts]
        params = [self.start(c, process="connect") for c in clients]
        codes = [self.upstream.issue(p, "google", {"sub": "contended"}) for p in params]

        def finish(i):
            return self.callback(clients[i], "google", params[i], codes[i]).status_code

        self.assertCountEqual(parallel(lambda: finish(0), lambda: finish(1)), [302, 409])
        self.assertEqual(SocialAccount.objects.filter(uid="contended").count(), 1)

    def test_csrf_state_replay_cross_provider_and_cross_browser_are_rejected(self):
        strict = Client(enforce_csrf_checks=True, HTTP_HOST="localhost:8010")
        self.assertEqual(strict.get("/accounts/google/login/").status_code, 200)
        self.assertEqual(strict.post("/accounts/google/login/").status_code, 403)
        self.assertEqual(
            strict.post(
                "/accounts/apple/login/callback/",
                {"state": "missing", "code": "unused"},
                HTTP_ORIGIN="https://other.example.org",
            ).status_code,
            403,
        )
        c = browser()
        params = self.start(c)
        code = self.upstream.issue(params, "google", {"email": mailbox(), "email_verified": True})
        self.assertEqual(self.callback(browser(), "google", params, code).status_code, 400)
        self.assertEqual(self.callback(c, "apple", params, code).status_code, 400)
        self.assertEqual(self.callback(c, "google", params, code).status_code, 302)
        self.assertEqual(self.callback(c, "google", params, code).status_code, 400)
        self.assertEqual(User.objects.count(), 1)

    def test_signed_token_policy_and_nonce_for_each_provider(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        for provider in ("google", "apple"):
            for claims, signer, omit in (
                ({"nonce": "different"}, None, False),
                ({"iss": "https://other.example.org"}, None, False),
                ({"aud": "other-registration"}, None, False),
                ({"azp": "other-registration"}, None, False),
                ({"exp": 1}, None, False),
                ({"sub": ""}, None, False),
                ({}, other, False),
                ({}, None, True),
            ):
                c = browser()
                params = self.start(c, provider)
                code = self.upstream.issue(
                    params,
                    provider,
                    {"email": mailbox(), "email_verified": True, **claims},
                    signer,
                    omit,
                )
                reply = self.callback(c, provider, params, code)
                self.assertEqual(reply.status_code, 400, (provider, list(claims), omit))
                self.assertNotIn("_auth_user_id", c.session)
        self.assertFalse(User.objects.exists())

    def test_callback_and_provider_registration_are_bound_to_central_host(self):
        for host in ["listener.example.org", "studio.example.org", "admin.example.org"]:
            with override_settings(ALLOWED_HOSTS=[host, "localhost"]):
                c = Client(HTTP_HOST=host)
                self.assertEqual(c.post("/accounts/google/login/").status_code, 404)
                self.assertEqual(c.get("/accounts/google/login/callback/").status_code, 404)
        c = browser()
        for destination in (
            "https://studio.example.org/done",
            "//admin.example.org/done",
            "/admin/",
        ):
            self.assertEqual(
                c.post("/accounts/google/login/", QUERY_STRING="next=" + destination).status_code,
                400,
            )
        params = self.start(c)
        code = self.upstream.issue(params, "google")
        changed = {
            **self.upstream.registrations,
            "google": {"client_id": "different", "secret": secrets.token_urlsafe(24)},
        }
        with override_settings(SOCIAL_REGISTRATIONS=changed):
            self.assertEqual(self.callback(c, "google", params, code).status_code, 400)
        self.assertFalse(self.upstream.requests)
        self.assertEqual(c.post("/accounts/google/login/token/").status_code, 404)
        self.assertEqual(post(c, "auth/provider/token", provider="google").status_code, 404)

    def test_cancel_consent_denial_outage_and_retry(self):
        for provider in ("google", "apple"):
            c = browser()
            self.assertEqual(
                self.callback(
                    c, provider, self.start(c, provider), error="access_denied"
                ).status_code,
                400,
            )
            for failure in ("timeout", "unavailable"):
                self.upstream.failure = failure
                self.assertEqual(
                    self.complete(c, provider, email=mailbox(), email_verified=True).status_code,
                    503,
                )
                self.assertNotIn("_auth_user_id", c.session)
            self.upstream.failure = None
            self.assertEqual(
                self.complete(c, provider, email=mailbox(), email_verified=True).status_code, 302
            )

    def test_unlink_checks_fresh_owner_and_keeps_last_viable_credential(self):
        user, password = verified()
        link = SocialAccount.objects.create(user=user, provider="google", uid="one")
        c = self.local_login(user, password, reauth=False)
        self.assertEqual(c.post("/accounts/3rdparty/", {"account": link.pk}).status_code, 403)
        post(c, "auth/reauthenticate", password=password)
        user.set_unusable_password()
        user.save(update_fields=["password"])
        # A passwordless social signup has a verified mailbox and can establish a password through recovery.
        social = browser()
        self.complete(social, sub="one")
        self.assertNotEqual(
            social.post("/accounts/3rdparty/", {"account": link.pk}).status_code, 302
        )
        from allauth.socialaccount.internal.flows.connect import validate_disconnect
        from django.core.exceptions import ValidationError
        from django.test import RequestFactory

        with self.assertRaises(ValidationError):
            validate_disconnect(RequestFactory().get("/"), link.__class__.objects.get(pk=link.pk))
        recovery = browser()
        post(recovery, "auth/password/request", email=user.email)
        fresh = secrets.token_urlsafe(24)
        post(recovery, "auth/password/reset", key=delivered_code(user.email), password=fresh)
        user.refresh_from_db()
        c = self.local_login(user, fresh)
        self.assertEqual(c.post("/accounts/3rdparty/", {"account": link.pk}).status_code, 302)
        self.assertFalse(SocialAccount.objects.exists())
        self.assertIn("_auth_user_id", c.session)

    def test_storage_guards_and_registrations(self):
        user, _ = verified()
        row = SocialAccount.objects.create(user=user, provider="google", uid="stable")
        other, _ = verified()
        for operation in (
            lambda: SocialAccount.objects.filter(pk=row.pk).update(user=other),
            lambda: SocialAccount.objects.filter(pk=row.pk).update(extra_data={"name": "private"}),
            lambda: SocialAccount.objects.create(user=other, provider="google", uid="stable"),
            lambda: SocialToken.objects.create(account=row, token=secrets.token_urlsafe(24)),
            lambda: SocialApp.objects.create(
                provider="google", name="duplicate", client_id="untrusted"
            ),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                operation()
        self.assertTrue(
            all(not admin.site.is_registered(m) for m in (SocialApp, SocialAccount, SocialToken))
        )
        with override_settings(SOCIAL_REGISTRATIONS={}):
            self.assertEqual(browser().post("/accounts/google/login/").status_code, 404)
            self.assertEqual(browser().post("/accounts/apple/login/").status_code, 404)
        with patch.dict(os.environ, {"GREENFIELD_GOOGLE_CLIENT_ID": "incomplete"}, clear=True):
            with self.assertRaises(ImproperlyConfigured):
                registrations()
        sensitive = secrets.token_urlsafe(32)
        with patch.dict(os.environ, {"GREENFIELD_APPLE_PRIVATE_KEY": sensitive}, clear=True):
            with self.assertRaises(ImproperlyConfigured) as error:
                registrations()
        self.assertNotIn(sensitive, str(error.exception))

    def test_suspended_user_and_browser_session_separation(self):
        user, pw = verified()
        c = self.local_login(user, pw)
        self.complete(c, process="connect", sub="saved")
        set_account_status(actor=status_operator(), user_id=user.pk, action=StatusAction.SUSPEND)
        another = browser()
        self.assertEqual(
            self.complete(another, sub="saved", email=user.email, email_verified=True).status_code,
            409,
        )
        for token in self.upstream.tokens[-3:]:
            r = browser().get(ROOT + "auth/session", HTTP_AUTHORIZATION="Bearer " + token)
            self.assertFalse(r.json()["meta"]["is_authenticated"])
        self.assertEqual(SocialAccount.objects.get().user, user)

    def test_headless_redirect_and_unlink_use_the_same_central_services(self):
        user, password = verified()
        c = self.local_login(user, password)
        target = "/accounts/3rdparty/"
        form = {
            "provider": "google",
            "process": "connect",
            "callback_url": settings.AUTH_ISSUER + target,
        }
        response = c.post(ROOT + "auth/provider/redirect", form)
        self.assertEqual(response.status_code, 302)
        params = {k: v[0] for k, v in parse_qs(urlsplit(response.url).query).items()}
        code = self.upstream.issue(params, "google", {"sub": "headless-sub"})
        self.assertEqual(self.callback(c, "google", params, code).url, target)
        route = ROOT + "account/providers"
        listing = c.get(route)
        self.assertEqual(listing.json()["data"][0]["uid"], "headless-sub")
        result = c.delete(
            route,
            {"provider": "google", "account": "headless-sub"},
            content_type="application/json",
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["data"], [])
        self.assertFalse(SocialAccount.objects.exists())

    def test_social_signup_canonicalizes_international_contact_and_serializes_retries(self):
        email = "CAFE\u0301." + secrets.token_hex(4) + "@Bücher.de"
        left, right = browser(), browser()
        params = [self.start(c) for c in (left, right)]
        codes = [
            self.upstream.issue(
                p, "google", {"sub": "same", "email": email, "email_verified": True}
            )
            for p in params
        ]
        outcomes = parallel(
            lambda: self.callback(left, "google", params[0], codes[0]).status_code,
            lambda: self.callback(right, "google", params[1], codes[1]).status_code,
        )
        self.assertEqual(outcomes, [302, 302])
        row = SocialAccount.objects.get(uid="same")
        self.assertIn("café.", row.user.email)
        self.assertTrue(row.user.email.endswith("@xn--bcher-kva.de"))
        self.assertTrue(
            EmailAddress.objects.get(user=row.user, email=row.user.email, primary=True).verified
        )
        self.assertEqual(left.session["_auth_user_id"], right.session["_auth_user_id"])

    def test_expired_state_is_rejected_before_exchange_and_request_can_restart(self):
        from allauth.socialaccount.internal import statekit

        c = browser()
        params = self.start(c)
        code = self.upstream.issue(params, "google", {"email": mailbox(), "email_verified": True})
        with patch.object(statekit, "STATE_TTL", -1):
            self.assertEqual(self.callback(c, "google", params, code).status_code, 400)
        self.assertFalse(self.upstream.requests)
        self.assertEqual(self.callback(c, "google", params, code).status_code, 400)
        self.assertEqual(self.complete(c, email=mailbox(), email_verified=True).status_code, 302)

    def test_environment_registration_files_and_disabled_provider_removal(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            signing = Path(tmp) / "apple.pem"
            signing.write_text(self.upstream.registrations["apple"]["settings"]["certificate_key"])
            google_secret = Path(tmp) / "google-key"
            google_secret.write_text(self.upstream.registrations["google"]["secret"])
            with patch.dict(
                os.environ,
                {
                    "GREENFIELD_APPLE_PRIVATE_KEY_FILE": str(signing),
                    "GREENFIELD_APPLE_CLIENT_ID": "example.service.test",
                    "GREENFIELD_APPLE_KEY_ID": self.upstream.kid,
                    "GREENFIELD_APPLE_TEAM_ID": "TESTTEAM01",
                    "GREENFIELD_GOOGLE_CLIENT_ID": "google-central-test",
                    "GREENFIELD_GOOGLE_CLIENT_SECRET_FILE": str(google_secret),
                },
                clear=True,
            ):
                self.assertTrue(registrations() == self.upstream.registrations)
        user, pw = verified()
        c = self.local_login(user, pw)
        self.complete(c, process="connect", sub="before-disable")
        row = SocialAccount.objects.get()
        with override_settings(SOCIAL_REGISTRATIONS={}):
            self.assertContains(c.get("/accounts/3rdparty/"), "Remove Google")
            self.assertEqual(c.post("/accounts/3rdparty/", {"account": row.pk}).status_code, 302)
        self.assertFalse(SocialAccount.objects.exists())

    def test_identity_guard_rollback_and_reapply_preserve_binding_and_verification(self):
        from django.core.management import call_command
        from django.db import connection

        user, _ = verified()
        SocialAccount.objects.create(user=user, provider="apple", uid="retained")
        opts = {"verbosity": 0, "interactive": False}
        call_command("migrate", "identity", "0003_public_accounts", **opts)
        self.addCleanup(call_command, "migrate", "identity", **opts)
        with connection.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_constraint WHERE conname='identity_social_minimum'")
            self.assertIsNone(cur.fetchone())
        call_command("migrate", "identity", **opts)
        self.assertEqual(SocialAccount.objects.get(uid="retained").user_id, user.pk)
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SocialAccount.objects.filter(uid="retained").update(uid="changed")

    def test_same_owner_parallel_connect_is_idempotent_and_notifications_are_private(self):
        from django.core import mail

        from domains.events.models import EventRecord

        user, password = verified()
        clients = [self.local_login(user, password), self.local_login(user, password)]
        params = [self.start(c, process="connect") for c in clients]
        codes = [self.upstream.issue(p, "google", {"sub": "one-binding"}) for p in params]
        mail.outbox.clear()

        def finish(i):
            return self.callback(clients[i], "google", params[i], codes[i]).status_code

        with self.assertLogs("config.http") as records:
            self.assertEqual(parallel(lambda: finish(0), lambda: finish(1)), [302, 302])
        self.assertEqual(SocialAccount.objects.filter(user=user, uid="one-binding").count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        event = EventRecord.objects.get(producer="django.identity", aggregate_id=user.pk)
        self.assertEqual(event.event_type, "identity.lifecycle.changed")
        visible = repr([vars(r) for r in records.records]) + mail.outbox[0].body
        for value in [*self.upstream.tokens, *codes, *[p["nonce"] for p in params]]:
            self.assertNotIn(value, visible)
            self.assertNotIn(value.encode(), event.frame_bytes())

    @override_settings(ACCOUNT_RATE_LIMITS={"social_start": "1/m/ip"})
    def test_rate_limit_and_provider_parameters_are_owned_by_the_server(self):
        c = browser()
        r = c.post("/accounts/google/login/?scope=profile&auth_params=prompt%3Dnone")
        params = {k: v[0] for k, v in parse_qs(urlsplit(r.url).query).items()}
        self.assertEqual(set(params["scope"].split()), {"openid", "email"})
        self.assertNotIn("prompt", params)
        self.assertEqual(c.post("/accounts/google/login/").status_code, 429)
        self.assertEqual(browser().post("/accounts/google/login/").status_code, 302)
