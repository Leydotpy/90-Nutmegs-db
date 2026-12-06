import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth.hashers import PBKDF2PasswordHasher, identify_hasher
from django.contrib.sessions.models import Session
from django.core import mail
from django.core.management import call_command
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import Client, TransactionTestCase, override_settings
from django.utils import timezone

from domains.identity.account_adapter import AccountAdapter
from domains.identity.models import PendingSignup, StatusAction, User
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator

ROOT = "/_allauth/browser/v1/"


def browser():
    network = uuid4().hex
    return Client(
        HTTP_HOST="localhost:8010", REMOTE_ADDR=f"2001:db8:{network[:4]}:{network[4:8]}::1"
    )


def post(client, route, **fields):
    return client.post(ROOT + route, fields, content_type="application/json")


def mailbox():
    return f"{uuid4().hex}@example.org"


def delivered_code(address):
    for message in reversed(mail.outbox):
        if message.to == [address]:
            match = re.search(r"(?m)^([A-Z]{4}-[A-Z]{4})$", message.body)
            if match:
                return match[1]
    raise AssertionError("No challenge delivered to fixture mailbox")


def verified(email=None, **fields):
    password = secrets.token_urlsafe(24)
    user = User.objects.create_user(email or mailbox(), password, **fields)
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    return user, password


def parallel(*actions):
    ready = Barrier(len(actions))

    def run(action):
        close_old_connections()
        try:
            ready.wait(timeout=10)
            return action()
        finally:
            connection.close()

    with ThreadPoolExecutor(len(actions)) as pool:
        return list(pool.map(run, actions))


class BrowserAccountTests(TransactionTestCase):
    def test_signup_uses_canonical_unicode_key_verifies_and_rotates_session(self):
        client = browser()
        local = uuid4().hex[:8]
        key = f"café.{local}+test@xn--bcher-kva.de"
        incoming = f"  CAFE\u0301.{local}+Test@Bücher.de  "
        password = secrets.token_urlsafe(24)
        signup = post(client, "auth/signup", email=incoming, password=password)
        self.assertEqual(signup.status_code, 401)
        self.assertFalse(signup.json()["meta"]["is_authenticated"])
        self.assertNotIn("_auth_user_id", client.session)
        pending = client.session.session_key
        user = User.objects.get(email=key)
        self.assertTrue(PendingSignup.objects.filter(user=user).exists())
        self.assertFalse(EmailAddress.objects.get(user=user).verified)
        code = delivered_code(key)
        self.assertEqual(post(browser(), "auth/email/verify", key=code).status_code, 409)
        result = post(client, "auth/email/verify", key=code)
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("session_token", result.json()["meta"])
        self.assertEqual(client.session["_auth_user_id"], str(user.pk))
        self.assertFalse(Session.objects.filter(session_key=pending).exists())
        self.assertTrue(EmailAddress.objects.get(user=user, primary=True).verified)
        self.assertFalse(PendingSignup.objects.filter(user=user).exists())
        self.assertEqual(post(client, "auth/email/verify", key=code).status_code, 409)
        self.assertEqual(
            post(browser(), "auth/login", email=incoming, password=password).status_code, 200
        )

    def test_duplicate_signup_and_recovery_have_the_same_public_response(self):
        user, password = verified()
        for route in ("auth/signup", "auth/password/request", "auth/code/request"):
            with self.subTest(route=route):
                extra = {"password": password} if route.endswith("signup") else {}
                known = post(browser(), route, email=user.email.upper(), **extra)
                unknown = post(browser(), route, email=mailbox(), **extra)
                self.assertEqual(known.status_code, 401)
                self.assertEqual(known.json(), unknown.json())
        self.assertEqual(User.objects.filter(email=user.email).count(), 1)
        self.assertFalse(PendingSignup.objects.filter(user=user).exists())

    def test_rendered_browser_forms_support_signup_login_verification_and_redirects(self):
        client = browser()
        email, password = mailbox(), secrets.token_urlsafe(24)
        r = client.post(
            "/accounts/signup/",
            {"email": email.upper(), "password1": password, "password2": password},
        )
        self.assertRedirects(r, "/accounts/confirm-email/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", client.session)
        self.assertEqual(
            client.post("/accounts/confirm-email/", {"code": delivered_code(email)}).status_code,
            302,
        )
        self.assertIn("_auth_user_id", client.session)
        client = browser()
        r = client.post(
            "/accounts/login/?next=https://elsewhere.invalid/",
            {"login": email, "password": password},
        )
        self.assertRedirects(r, "/accounts/email/", fetch_redirect_response=False)
        self.assertEqual(client.get(r.url).status_code, 200)
        adapter = AccountAdapter()
        for candidate in (
            "//elsewhere.invalid/",
            "https://localhost:8010/",
            "/\\elsewhere.invalid",
            "javascript:void(0)",
        ):
            self.assertFalse(adapter.is_safe_url(candidate))
        self.assertTrue(adapter.is_safe_url("http://localhost:8010/accounts/email/"))

    def test_cookie_csrf_and_exact_issuer_origin_for_both_browser_surfaces(self):
        c = Client(enforce_csrf_checks=True, HTTP_HOST="localhost:8010")
        data = {"email": mailbox(), "password": secrets.token_urlsafe(24)}
        self.assertEqual(c.get("/accounts/login/", HTTP_HOST="testserver").status_code, 404)
        self.assertEqual(c.get(ROOT + "auth/session", HTTP_HOST="testserver").status_code, 404)
        self.assertEqual(c.get("/_allauth/app/v1/auth/session").status_code, 404)
        self.assertEqual(post(c, "auth/signup", **data).status_code, 403)
        form = c.get("/accounts/login/")
        token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', form.content)[1].decode()
        with override_settings(CSRF_TRUSTED_ORIGINS=["http://other.example.org"]):
            r = c.post(
                ROOT + "auth/signup",
                data,
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
                HTTP_ORIGIN="http://other.example.org",
            )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(c.post("/accounts/signup/", data).status_code, 403)
        r = c.post(
            ROOT + "auth/signup",
            data,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            HTTP_ORIGIN="http://localhost:8010",
        )
        self.assertEqual(r.status_code, 401)
        self.assertIn("no-store", r.headers["Cache-Control"])

    def test_login_password_upgrades_hash_and_obeys_password_policy(self):
        user, password = verified()
        hasher = PBKDF2PasswordHasher()
        User.objects.filter(pk=user.pk).update(
            password=hasher.encode(password, hasher.salt(), iterations=1000)
        )
        self.assertEqual(
            post(browser(), "auth/login", email=user.email, password=password).status_code, 200
        )
        user.refresh_from_db()
        self.assertFalse(identify_hasher(user.password).must_update(user.password))
        r = post(browser(), "auth/signup", email=mailbox(), password="123")
        self.assertEqual(r.status_code, 400)

    def test_password_reset_is_bound_to_session_expires_and_is_single_use(self):
        user, old_password = verified()
        new_password = secrets.token_urlsafe(24)
        first, second = browser(), browser()
        for c in (first, second):
            self.assertEqual(post(c, "auth/password/request", email=user.email).status_code, 401)
            if c is first:
                earlier = delivered_code(user.email)
        code = delivered_code(user.email)
        self.assertEqual(
            post(browser(), "auth/password/reset", key=code, password=new_password).status_code, 409
        )
        with override_settings(ACCOUNT_PASSWORD_RESET_BY_CODE_TIMEOUT=-1):
            self.assertEqual(
                post(second, "auth/password/reset", key=code, password=new_password).status_code,
                409,
            )
        user.refresh_from_db()
        self.assertTrue(user.check_password(old_password))
        post(second, "auth/password/request", email=user.email)
        code = delivered_code(user.email)
        result = post(second, "auth/password/reset", key=code, password=new_password)
        self.assertEqual(result.status_code, 401)
        self.assertNotIn("_auth_user_id", second.session)
        self.assertEqual(
            post(second, "auth/password/reset", key=code, password=old_password).status_code, 409
        )
        self.assertEqual(
            post(first, "auth/password/reset", key=earlier, password=old_password).status_code, 409
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))

    def test_login_code_attempt_limit_expiry_replay_and_recovery(self):
        user, _ = verified()
        c = browser()
        post(c, "auth/code/request", email=user.email)
        exhausted = delivered_code(user.email)
        for _ in range(5):
            self.assertEqual(post(c, "auth/code/confirm", code="invalid").status_code, 400)
        self.assertEqual(post(c, "auth/code/confirm", code=exhausted).status_code, 409)
        post(c, "auth/code/request", email=user.email)
        expired = delivered_code(user.email)
        with override_settings(ACCOUNT_LOGIN_BY_CODE_TIMEOUT=-1):
            self.assertEqual(post(c, "auth/code/confirm", code=expired).status_code, 409)
        post(c, "auth/code/request", email=user.email)
        fresh = delivered_code(user.email)
        self.assertEqual(post(c, "auth/code/confirm", code=fresh).status_code, 200)
        self.assertEqual(post(c, "auth/code/confirm", code=fresh).status_code, 409)

    def test_suspension_and_unverified_mailboxes_cannot_use_passwordless_recovery(self):
        user, password = verified()
        c = browser()
        post(c, "auth/code/request", email=user.email)
        code = delivered_code(user.email)
        set_account_status(actor=status_operator(), user_id=user.pk, action=StatusAction.SUSPEND)
        self.assertEqual(post(c, "auth/code/confirm", code=code).status_code, 409)
        self.assertNotEqual(
            post(c, "auth/login", email=user.email, password=password).status_code, 200
        )
        unverified = User.objects.create_user(mailbox(), password)
        staff, _ = verified(is_staff=True)
        for email in (user.email, unverified.email, staff.email):
            mail.outbox.clear()
            post(browser(), "auth/code/request", email=email)
            self.assertFalse(any("sign-in code is listed" in m.body for m in mail.outbox))
        for subject in (user, unverified, staff):
            mail.outbox.clear()
            reply = post(browser(), "auth/password/request", email=subject.email)
            self.assertEqual(reply.status_code, 401)
            self.assertFalse(any("password reset code is listed" in m.body for m in mail.outbox))

    def test_email_change_requires_recent_auth_and_updates_both_owners_atomically(self):
        user, password = verified()
        new_email = mailbox()
        c = browser()
        post(c, "auth/login", email=user.email, password=password)
        session = c.session
        methods = session["account_authentication_methods"]
        methods[-1]["at"] -= 360
        session["account_authentication_methods"] = methods
        session.save()
        r = post(c, "account/email", email=new_email)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(post(c, "auth/reauthenticate", password=password).status_code, 200)
        self.assertEqual(post(c, "account/email", email=new_email.upper()).status_code, 200)
        old = user.email
        user.refresh_from_db()
        self.assertEqual(user.email, old)
        before = c.session.session_key
        self.assertEqual(
            post(c, "auth/email/verify", key=delivered_code(new_email)).status_code, 200
        )
        user.refresh_from_db()
        self.assertEqual(user.email, new_email)
        self.assertEqual(
            list(
                EmailAddress.objects.filter(user=user).values_list("email", "primary", "verified")
            ),
            [(new_email, True, True)],
        )
        self.assertFalse(Session.objects.filter(session_key=before).exists())
        self.assertEqual(
            post(browser(), "auth/login", email=old, password=password).status_code, 400
        )
        self.assertEqual(
            post(browser(), "auth/login", email=new_email, password=password).status_code, 200
        )

    def test_cross_table_reservations_canonical_form_and_deferred_primary(self):
        user, _ = verified()
        other = User.objects.create_user(mailbox())
        pending = mailbox()
        EmailAddress.objects.create(user=other, email=pending)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=user.pk).update(email=pending)
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmailAddress.objects.create(user=other, email=user.email)
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmailAddress.objects.filter(email=pending).update(email=pending.upper())
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=user.pk).update(email=mailbox())
        user.refresh_from_db()
        self.assertTrue(
            EmailAddress.objects.filter(user=user, email=user.email, verified=True).exists()
        )

    def test_expiry_releases_only_unverified_public_signups(self):
        password = secrets.token_urlsafe(24)
        pending, held, bootstrap = mailbox(), mailbox(), User.objects.create_user(mailbox())
        clients = [browser(), browser()]
        for c, email in zip(clients, (pending, held), strict=True):
            post(c, "auth/signup", email=email, password=password)
        protected = User.objects.get(email=held)
        set_account_status(
            actor=status_operator(), user_id=protected.pk, action=StatusAction.SUSPEND
        )
        PendingSignup.objects.update(created_at=timezone.now() - timedelta(days=8))
        r = post(clients[0], "auth/email/verify", key=delivered_code(pending))
        self.assertNotIn("_auth_user_id", clients[0].session)
        self.assertNotEqual(r.status_code, 200)
        result = StringIO()
        call_command("expire_pending_signups", stdout=result)
        self.assertEqual(result.getvalue().strip(), "1")
        self.assertFalse(User.objects.filter(email=pending).exists())
        self.assertEqual(User.objects.filter(pk__in=[bootstrap.pk, protected.pk]).count(), 2)

    @override_settings(ACCOUNT_RATE_LIMITS={"confirm_email": "10/m/key"})
    def test_competing_signup_and_email_change_have_one_owner(self):
        user, password = verified()
        target = mailbox()
        c = browser()
        post(c, "auth/login", email=user.email, password=password)
        self.assertEqual(post(c, "auth/reauthenticate", password=password).status_code, 200)
        self.assertEqual(post(c, "account/email", email=target).status_code, 200)
        key = delivered_code(target)
        change, signup = parallel(
            lambda: post(c, "auth/email/verify", key=key).status_code,
            lambda: (
                post(browser(), "auth/signup", email=target.upper(), password=password).status_code
            ),
        )
        self.assertIn(change, (200, 400, 409, 401))
        self.assertEqual(signup, 401)
        owner = User.objects.get(email=target)
        self.assertEqual(
            list(EmailAddress.objects.filter(email=target).values_list("user_id", flat=True)),
            [owner.pk],
        )
        self.assertEqual(User.objects.count(), 1 if owner.pk == user.pk else 2)

    def test_concurrent_confirmation_uses_one_session_challenge_once(self):
        user, _ = verified()
        original = browser()
        post(original, "auth/code/request", email=user.email)
        key = delivered_code(user.email)
        copy = browser()
        copy.cookies[settings.SESSION_COOKIE_NAME] = original.cookies[
            settings.SESSION_COOKIE_NAME
        ].value
        outcomes = parallel(
            lambda: post(original, "auth/code/confirm", code=key).status_code,
            lambda: post(copy, "auth/code/confirm", code=key).status_code,
        )
        self.assertCountEqual(outcomes, [200, 409])

    @override_settings(
        ACCOUNT_RATE_LIMITS={
            "reset_password": "1/m/key,2/m/ip",  # pragma: allowlist secret (rate limit)
        }
    )
    def test_shared_limits_cover_recipient_and_peer_and_allow_another_peer(self):
        address = mailbox()
        self.assertEqual(post(browser(), "auth/password/request", email=address).status_code, 401)
        self.assertEqual(
            post(browser(), "auth/password/request", email=address.upper()).status_code, 429
        )
        c = browser()
        for expected in (401, 401, 429):
            self.assertEqual(
                post(c, "auth/password/request", email=mailbox()).status_code, expected
            )
        self.assertEqual(post(browser(), "auth/password/request", email=mailbox()).status_code, 401)

    def test_delivery_failure_and_rollback_do_not_publish_credentials(self):
        from smtplib import SMTPException

        from allauth.core import context
        from django.test import RequestFactory

        email = mailbox()
        sensitive = secrets.token_urlsafe(24)
        with (
            patch(
                "django.core.mail.message.EmailMessage.send", side_effect=SMTPException(sensitive)
            ),
            self.assertLogs("domains.identity.browser", level="ERROR") as logs,
        ):
            result = post(browser(), "auth/signup", email=email, password=sensitive)
        self.assertEqual(result.status_code, 401)
        self.assertNotIn(sensitive, "".join(logs.output))
        self.assertNotIn(email, "".join(logs.output))
        request = RequestFactory().get("/", HTTP_HOST="localhost:8010")
        with context.request_context(request), transaction.atomic():
            AccountAdapter().send_mail("account/email/account_already_exists", email, {})
            transaction.set_rollback(True)
        self.assertEqual(mail.outbox, [])

    def test_verification_limits_and_lazy_re_registration_after_expiry(self):
        address, password = mailbox(), secrets.token_urlsafe(24)
        c = browser()
        post(c, "auth/signup", email=address, password=password)
        key = delivered_code(address)
        old = User.objects.get(email=address)
        for _ in range(5):
            self.assertEqual(post(c, "auth/email/verify", key="invalid").status_code, 400)
        self.assertEqual(post(c, "auth/email/verify", key=key).status_code, 409)
        PendingSignup.objects.filter(user=old).update(created_at=timezone.now() - timedelta(days=8))
        other = browser()
        with override_settings(ACCOUNT_RATE_LIMITS={"confirm_email": "5/m/key"}):
            result = post(other, "auth/signup", email=address, password=secrets.token_urlsafe(24))
        self.assertEqual(result.status_code, 401)
        self.assertFalse(User.objects.filter(pk=old.pk).exists())
        self.assertFalse(EmailAddress.objects.get(email=address).verified)
        with override_settings(ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT=-1):
            self.assertEqual(
                post(other, "auth/email/verify", key=delivered_code(address)).status_code, 409
            )

    @override_settings(ACCOUNT_RATE_LIMITS={"confirm_email": "10/m/key"})
    def test_parallel_duplicate_signups_do_not_replace_the_original_credentials(self):
        address, first, second = mailbox(), secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        a, b = parallel(
            lambda: post(browser(), "auth/signup", email=address, password=first),
            lambda: post(browser(), "auth/signup", email=address.upper(), password=second),
        )
        self.assertEqual(a.json(), b.json())
        self.assertEqual(a.status_code, 401)
        user = User.objects.get(email=address)
        self.assertEqual(sum(user.check_password(p) for p in [first, second]), 1)
        self.assertEqual(EmailAddress.objects.filter(email=address).count(), 1)
        self.assertEqual(PendingSignup.objects.count(), 1)

    def test_previous_mailbox_cannot_complete_login_or_reset_after_email_change(self):
        user, password = verified()
        login, reset, owner = browser(), browser(), browser()
        post(login, "auth/code/request", email=user.email)
        login_code = delivered_code(user.email)
        post(reset, "auth/password/request", email=user.email)
        reset_code = delivered_code(user.email)
        post(owner, "auth/login", email=user.email, password=password)
        post(owner, "auth/reauthenticate", password=password)
        next_address = mailbox()
        post(owner, "account/email", email=next_address)
        self.assertEqual(
            post(owner, "auth/email/verify", key=delivered_code(next_address)).status_code, 200
        )
        self.assertEqual(post(login, "auth/code/confirm", code=login_code).status_code, 409)
        self.assertEqual(
            post(
                reset, "auth/password/reset", key=reset_code, password=secrets.token_urlsafe(24)
            ).status_code,
            409,
        )

    def test_limiter_outage_is_retryable_and_does_not_create_accounts(self):
        from redis.exceptions import ConnectionError as RedisConnectionError

        with patch(
            "django.core.cache.backends.redis.RedisCache.add", side_effect=RedisConnectionError
        ):
            reply = post(
                browser(), "auth/signup", email=mailbox(), password=secrets.token_urlsafe(24)
            )
        self.assertEqual(reply.status_code, 503)
        self.assertEqual(reply.json()["errors"], [{"code": "temporarily_unavailable"}])
        self.assertFalse(User.objects.exists())

    def test_international_smtp_envelope_uses_negotiation_and_preserves_recipient(self):
        from smtplib import SMTP, SMTPNotSupportedError
        from unittest.mock import Mock

        from django.core.mail import EmailMessage

        from domains.identity.mail import AccountSMTPBackend

        backend = AccountSMTPBackend()
        address = "café@xn--bcher-kva.de"
        message = EmailMessage("Account", "Fixture", "sender@example.org", [address])
        smtp = SMTP()
        backend.connection = smtp
        smtp.ehlo_or_helo_if_needed = Mock()
        smtp.sendmail = Mock(return_value={})
        with self.assertRaises(SMTPNotSupportedError):
            backend._send(message)
        smtp.sendmail.assert_not_called()
        smtp.esmtp_features["smtputf8"] = ""
        self.assertTrue(backend._send(message))
        sender, recipients, wire, features, _ = smtp.sendmail.call_args.args
        self.assertEqual((sender, recipients), ("sender@example.org", [address]))
        self.assertIn("SMTPUTF8", features)
        self.assertIn(("To: " + address).encode(), wire)

    def test_account_migration_rolls_back_and_preserves_bootstrap_identity_on_reapply(self):
        user, password = verified()
        subject, address, digest = user.pk, user.email, user.password
        args = {"verbosity": 0, "interactive": False}
        call_command("migrate", "identity", "0002_account_foundation", **args)
        self.addCleanup(call_command, "migrate", "identity", **args)
        from django.contrib.auth.hashers import make_password
        from django.db.migrations.executor import MigrationExecutor

        historical = (
            MigrationExecutor(connection)
            .loader.project_state([("identity", "0002_account_foundation")])
            .apps
        )
        bootstrap = historical.get_model("identity", "User").objects.create(
            email=mailbox(), password=make_password(password)
        )
        self.assertNotIn("identity_pendingsignup", connection.introspection.table_names())
        call_command("migrate", "identity", **args)
        user.refresh_from_db()
        self.assertEqual((user.pk, user.email, user.password), (subject, address, digest))
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        self.assertFalse(PendingSignup.objects.exists())
        self.assertFalse(EmailAddress.objects.filter(user_id=bootstrap.pk).exists())

    def test_html_password_reset_completes_with_a_fresh_password_login(self):
        user, old = verified()
        new = secrets.token_urlsafe(24)
        c = browser()
        r = c.post("/accounts/password/reset/", {"email": user.email})
        self.assertRedirects(r, "/accounts/password/reset/confirm/", fetch_redirect_response=False)
        key = delivered_code(user.email)
        result = c.post("/accounts/password/reset/confirm/", {"code": key})
        self.assertRedirects(
            result, "/accounts/password/reset/complete/", fetch_redirect_response=False
        )
        done = c.post("/accounts/password/reset/complete/", {"password1": new, "password2": new})
        self.assertRedirects(done, "/accounts/password/reset/done/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", c.session)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))
        self.assertFalse(user.check_password(old))

    def test_concurrent_database_writers_cannot_make_independent_cross_table_claims(self):
        existing = User.objects.create_user(mailbox())
        addr = mailbox()

        def claim(write):
            try:
                with transaction.atomic():
                    write()
            except IntegrityError:
                return False
            return True

        results = parallel(
            lambda: claim(lambda: User.objects.create_user(addr)),
            lambda: claim(lambda: EmailAddress.objects.create(user=existing, email=addr)),
        )
        self.assertCountEqual(results, [True, False])
        self.assertEqual(
            User.objects.filter(email=addr).count()
            + EmailAddress.objects.filter(email=addr).count(),
            1,
        )

    def test_secrets_stay_out_of_request_logs_and_domain_events(self):
        from domains.events.models import EventRecord

        c = browser()
        address, password = mailbox(), secrets.token_urlsafe(24)
        with self.assertLogs("config.http") as logs:
            post(c, "auth/signup", email=address, password=password)
            key = delivered_code(address)
            post(c, "auth/email/verify", key=key)
        for record in logs.records:
            self.assertTrue(
                all(value not in repr(vars(record)) for value in (key, password, address))
            )
        event = EventRecord.objects.get(producer="django.identity")
        self.assertEqual(event.event_type, "identity.lifecycle.changed")
        for value in (key, password, address):
            self.assertNotIn(value.encode(), event.frame_bytes())

    def test_reset_validation_and_attempt_budget_match_until_ownership_is_proved(self):
        user, _ = verified()
        known, unknown = browser(), browser()
        post(known, "auth/password/request", email=user.email)
        post(unknown, "auth/password/request", email=mailbox())
        invalid = "incorrect"

        def check(c, attempt):
            if attempt == 0:
                return post(c, "auth/password/reset", key=invalid, password="123")
            return c.get(ROOT + "auth/password/reset", HTTP_X_PASSWORD_RESET_KEY=invalid)

        for attempt in range(6):
            left, right = check(known, attempt), check(unknown, attempt)
            self.assertEqual(left.status_code, 400 if attempt < 5 else 409)
            self.assertEqual(left.json(), right.json())
