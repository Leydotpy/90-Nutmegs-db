import json
from dataclasses import dataclass, field
from datetime import timedelta
from io import StringIO
from time import monotonic, time
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import format_hotp_value, hotp_value
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from domains.identity.models import (
    StaffAccessRequest,
    StaffAppointment,
    StaffAudit,
    StaffRole,
    StatusAction,
    User,
)
from domains.identity.services import set_account_status
from domains.identity.staff import PREFIX, Capability, appointment
from tests.bff.checks import Harness
from tests.bff.models import AdminProof
from tests.identity_fixtures import status_operator
from tests.oidc_rp import peer
from tests.oidc_toolkit.fixtures import Transaction
from tests.oidc_toolkit.policy import refresh_record
from tests.test_public_accounts import parallel, verified

from .issuer import platform_actor

STAFF = "/api/v1/staff/"


@dataclass
class Member:
    user: User
    browser: Client
    secret: str = field(repr=False)
    factor: int
    password: str = field(repr=False)
    tokens: dict | None = field(default=None, repr=False)
    claims: dict | None = field(default=None, repr=False)

    @property
    def uid(self):
        return self.user.pk


class StaffFixture(Harness):
    def rp_factory(self, product):
        rp = super().rp_factory(product)
        if product == "admin":
            rp.resource = settings.ISSUER_CLIENTS[rp.id]["resource"]
            rp.scopes = "openid staff.read"
        return rp

    def member(self):
        self.user, self.password = verified()
        self.browser = self.sign_in()
        old = time() - 31
        with (
            patch("time.time", return_value=old),
            patch("tests.mfa_sessions.checks.time", return_value=old),
        ):
            secret = self.enroll_totp()
        factor = Authenticator.objects.get(user=self.user, type="totp")
        return Member(self.user, self.browser, secret, factor.pk, self.password)

    def bootstrap(self, first, second):
        call_command(
            "bootstrap_staff",
            "--custodian",
            str(first.uid),
            str(first.factor),
            "--custodian",
            str(second.uid),
            str(second.factor),
            "--ticket",
            str(uuid4()),
            stdout=StringIO(),
        )

    def step(self, member):
        value = format_hotp_value(hotp_value(member.secret, int(time()) // 30))
        self.assertEqual(
            self.call(
                "auth/2fa/reauthenticate", {"code": value}, client=member.browser
            ).status_code,
            200,
        )

    def tokens_for(self, member, scopes="openid staff.read staff.manage", rp=None):
        self.browser = member.browser
        flow = Transaction(rp or self.admin)
        code = flow.read_callback(self.consent(flow, scopes=scopes))
        reply = flow.exchange(self.endpoint("token_endpoint"), code)
        self.assertEqual(reply.status, 200)
        tokens = reply.json()
        member.claims = flow.verify_id(tokens["id_token"], self.keys())
        return tokens

    def activate(self, member, scopes="openid staff.read staff.manage"):
        self.step(member)
        member.tokens = self.tokens_for(member, scopes)
        return member

    def managers(self):
        first, second = self.member(), self.member()
        self.bootstrap(first, second)
        return self.activate(first), self.activate(second)

    def send(self, actor, data=None, path=STAFF, *, key=None):
        headers = {
            "Authorization": "Bearer " + actor.tokens["access_token"],
            "Content-Type": "application/json",
        }
        if data is not None:
            headers["Idempotency-Key"] = str(key or uuid4())
        return self.issuer.request(
            "GET" if data is None else "POST",
            path,
            headers=headers,
            body=json.dumps(data) if data is not None else None,
        )

    def proposal(self, actor, target, role=StaffRole.AUDIT):
        data = {
            "operation": "propose",
            "role": str(role),
            "subject": str(target.uid),
            "factor": target.factor,
            "ticket": str(uuid4()),
        }
        if role == StaffRole.RESPONDER:
            data["operation"] = "emergency"
            del data["role"]
        return self.send(actor, data)

    def request_change(self, actor, target, role=StaffRole.AUDIT):
        result = self.proposal(actor, target, role)
        self.assertEqual(result.status, 201)
        return result.json()["request"]

    def approve(self, actor, request):
        return self.send(actor, {"operation": "approve", "request": request})

    def appoint(self, first, second, target, role=StaffRole.AUDIT):
        pending = self.request_change(first, target, role)
        self.assertEqual(self.approve(second, pending).status, 204)

    def revoke(self, actor, target):
        return self.send(
            actor, {"operation": "deprovision", "subject": str(target.uid), "ticket": str(uuid4())}
        )


class StaffControls(StaffFixture):
    def test_public_account_flags_client_roles_and_weak_login_never_admit_staff(self):
        person = self.member()
        tx = Transaction(self.admin)
        authorize = self.endpoint("authorization_endpoint")
        params = {**tx.parameters(), "scope": "openid staff.read"}
        self.assertEqual(person.browser.get(authorize, params, secure=True).status_code, 403)
        person.user.is_staff = person.user.is_superuser = True
        person.user.save(update_fields=["is_staff", "is_superuser"])
        self.step(person)
        self.assertEqual(person.browser.get(authorize, params, secure=True).status_code, 403)
        self.assertEqual(
            self.admin.issuer.request(
                "GET", STAFF, headers={"X-Staff": "true", "X-AMR": "webauthn"}
            ).status,
            401,
        )
        self.assertIn(self.get(self.admin, "/accounts/signup/").status_code, (401, 405))
        other = self.member()
        with self.assertRaises(CommandError):
            self.bootstrap(person, other)
        self.assertFalse(StaffAudit.objects.exists())

    def test_real_mfa_token_purpose_and_issuer_assurance(self):
        owner, second = self.member(), self.member()
        self.bootstrap(owner, second)
        self.browser = owner.browser
        tx = Transaction(self.admin)
        auth = self.endpoint("authorization_endpoint")
        params = {**tx.parameters(), "scope": "openid staff.read"}
        self.assertEqual(
            self.browser.get(auth, params, secure=True).json()["error"],
            "mfa_reauthentication_required",
        )
        self.activate(owner)
        self.assertEqual(self.send(owner).json(), {"sub": str(owner.uid)})
        proof = AdminProof.objects.get(window__user=owner.user, appointment__isnull=False)
        self.assertEqual(proof.factor_id, owner.factor)
        self.assertLessEqual(proof.window.expires_at, proof.proved_at + timedelta(minutes=5))
        self.assertLess(proof.window.authenticated_at, proof.proved_at)
        claims = owner.claims
        self.assertEqual(claims["auth_time"], int(proof.window.authenticated_at.timestamp()))
        self.assertTrue({"amr", "acr"}.isdisjoint(claims))
        self.assertEqual(self.admin.bearer(STAFF, owner.tokens["id_token"]).status, 401)
        for rp in (self.web, self.studio):
            tokens = self.tokens_for(owner, "openid qualification.read", rp=rp)
            self.assertEqual(rp.bearer(STAFF, tokens["access_token"]).status, 401)
        narrow = self.tokens_for(owner, "openid")
        self.assertEqual(self.admin.bearer(STAFF, narrow["access_token"]).status, 403)
        self.assertEqual(self.admin.bearer("/proof/web/", owner.tokens["access_token"]).status, 401)
        with patch(
            "django.utils.timezone.now",
            return_value=timezone.now() + timedelta(minutes=5, seconds=1),
        ):
            self.assertEqual(self.send(owner).status, 401)
            self.assertEqual(self.refresh(self.admin, owner.tokens["refresh_token"]).status, 400)

    def test_two_person_assignment_audit_and_immediate_deprovision(self):
        first, second = self.managers()
        receiver = self.member()
        self.assertEqual(self.proposal(first, first).status, 403)
        req = self.request_change(first, receiver)
        self.assertEqual(self.approve(first, req).status, 403)
        self.assertFalse(StaffAppointment.objects.filter(user=receiver.user).exists())
        self.assertEqual(self.approve(second, req).status, 204)
        self.assertEqual(self.approve(second, req).status, 204)
        self.activate(receiver)
        self.assertEqual(self.send(receiver, path=STAFF + "?view=audit").status, 200)
        self.assertEqual(self.send(first, path=STAFF + "?view=audit").status, 403)
        self.assertEqual(self.revoke(receiver, first).status, 403)
        self.assertEqual(self.revoke(first, first).status, 403)
        started = monotonic()
        self.assertEqual(self.revoke(first, receiver).status, 204)
        self.assertEqual(self.send(receiver).status, 401)
        print(f"Staff deprovision through first protected denial: {monotonic() - started:.3f}s")
        self.assertEqual(self.refresh(self.admin, receiver.tokens["refresh_token"]).status, 400)
        self.assertEqual(self.send(second).status, 200)
        evidence = list(StaffAudit.objects.filter(subject_id=receiver.uid).order_by("id"))
        self.assertEqual(
            [item.action for item in evidence], ["proposed", "appointed", "deprovisioned"]
        )
        self.assertEqual([item.actor_id for item in evidence], [first.uid, second.uid, first.uid])
        self.assertEqual(evidence[0].ticket, evidence[1].ticket)
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffAudit.objects.filter(pk=evidence[0].pk).update(actor_id=receiver.uid)
        with self.assertRaises(IntegrityError), transaction.atomic():
            evidence[0].delete()
        self.appoint(first, second, receiver)
        self.assertEqual(self.send(receiver).status, 401)

    def test_changed_target_or_lost_initiator_grant_invalidates_pending_approval(self):
        first, second = self.managers()
        receiver = self.member()
        one = self.request_change(first, receiver)
        two = self.request_change(first, receiver, StaffRole.BILLING)
        self.assertEqual(self.approve(second, one).status, 204)
        self.assertEqual(self.revoke(second, receiver).status, 204)
        self.assertEqual(self.approve(second, two).status, 409)
        three = self.request_change(first, receiver)
        self.admin.revoke(first.tokens["refresh_token"])
        self.assertEqual(self.approve(second, three).status, 403)
        self.assertFalse(StaffAppointment.objects.filter(user=receiver.user).exists())

    def test_live_django_permission_scope_and_domain_boundary(self):
        first, second = self.managers()
        member = self.member()
        self.appoint(first, second, member, StaffRole.BILLING)
        self.activate(member, "openid staff.read staff.action")

        def credential(tokens):
            from oauth2_provider.models import get_application_model

            app = get_application_model().objects.get(client_id=self.admin.id)
            return refresh_record(tokens["refresh_token"], app).access_token

        bound = credential(member.tokens)
        self.assertEqual(
            platform_actor(
                bound, Capability.BILLING, authorize_target=lambda uid: uid == member.uid
            ),
            member.uid,
        )
        with self.assertRaises(PermissionDenied):
            platform_actor(bound, Capability.BILLING, authorize_target=lambda uid: uid == first.uid)
        member.user.groups.add(Group.objects.get(name=PREFIX + StaffRole.EXPORT))
        for action in (
            Capability.EXPORT,
            Capability.MODERATE,
            Capability.DESTRUCTIVE,
            Capability.GRANT,
        ):
            with self.assertRaises(PermissionDenied):
                platform_actor(bound, action, authorize_target=lambda uid: True)
        narrow = self.tokens_for(member, "openid staff.read")
        with self.assertRaises(PermissionDenied):
            platform_actor(
                credential(narrow), Capability.BILLING, authorize_target=lambda uid: True
            )
        perm = Permission.objects.get(codename=Capability.BILLING)
        Group.objects.get(name=PREFIX + StaffRole.BILLING).permissions.remove(perm)
        member.user.user_permissions.add(perm)
        with self.assertRaises(PermissionDenied):
            platform_actor(
                bound, Capability.BILLING, authorize_target=lambda uid: uid == member.uid
            )
        self.assertEqual(
            self.send(
                first,
                {
                    "operation": "propose",
                    "subject": str(member.uid),
                    "role": "security",
                    "factor": member.factor,
                    "ticket": str(uuid4()),
                    "tenant": str(uuid4()),
                },
            ).status,
            400,
        )
        self.assertEqual(self.send(member, path=STAFF + "?tenant=other").status, 400)

    def test_django_console_requires_live_device_bound_audit_grant_and_is_read_only(self):
        first, second = self.managers()
        auditor = self.member()
        self.appoint(first, second, auditor)
        self.step(auditor)
        self.assertNotEqual(auditor.browser.get("/admin/", secure=True).status_code, 200)
        auditor.tokens = self.tokens_for(auditor, "openid staff.read")
        self.assertEqual(auditor.browser.get("/admin/", secure=True).status_code, 200)
        self.assertEqual(
            auditor.browser.get("/admin/identity/staffaudit/", secure=True).status_code, 200
        )
        self.assertNotEqual(first.browser.get("/admin/", secure=True).status_code, 200)
        rows = StaffAudit.objects.count()
        for path in (
            "/admin/login/",
            "/admin/password_change/",
            "/admin/identity/user/add/",
            "/admin/auth/group/add/",
            "/admin/identity/staffaudit/add/",
        ):
            denied = auditor.browser.post(
                path,
                {"is_superuser": "on"},
                secure=True,
                headers={
                    "Origin": settings.AUTH_ISSUER,
                    "X-CSRFToken": auditor.browser.cookies[settings.CSRF_COOKIE_NAME].value,
                },
            )
            self.assertIn(denied.status_code, (403, 404, 405), path)
        self.assertEqual(StaffAudit.objects.count(), rows)
        foreign = peer(csrf=True)
        foreign.force_login(auditor.user)
        self.assertNotEqual(foreign.get("/admin/", secure=True).status_code, 200)
        self.assertEqual(self.revoke(first, auditor).status, 204)
        self.assertNotEqual(auditor.browser.get("/admin/", secure=True).status_code, 200)

    def test_reviewed_factor_removal_and_suspension_deny_existing_staff_grants(self):
        first, second = self.managers()
        Authenticator.objects.get(pk=first.factor).delete()
        self.assertEqual(self.send(first).status, 401)
        self.assertEqual(self.refresh(self.admin, first.tokens["refresh_token"]).status, 400)
        operator = status_operator()
        operator.is_superuser = True
        operator.save(update_fields=["is_superuser"])
        set_account_status(actor=operator, user_id=second.uid, action=StatusAction.SUSPEND)
        self.assertEqual(self.send(second).status, 401)

    def test_emergency_custodians_contain_an_incident_with_bounded_authority(self):
        first, second = self.managers()
        guardians = [self.member(), self.member()]
        for guardian in guardians:
            self.appoint(first, second, guardian, StaffRole.RECOVERY)
            self.activate(guardian)
        responder = self.member()
        self.assertEqual(self.proposal(first, responder, StaffRole.RESPONDER).status, 403)
        self.assertEqual(self.proposal(guardians[0], responder, StaffRole.SECURITY).status, 403)
        # The two normal custodians can both lose their grants during an incident.
        self.admin.revoke(first.tokens["refresh_token"])
        self.admin.revoke(second.tokens["refresh_token"])
        req = self.request_change(guardians[0], responder, StaffRole.RESPONDER)
        self.assertEqual(self.approve(guardians[0], req).status, 403)
        self.assertEqual(self.approve(guardians[1], req).status, 204)
        current = StaffAppointment.objects.get(user=responder.user)
        self.assertEqual(current.ends_at - current.starts_at, timedelta(minutes=15))
        self.activate(responder)
        self.assertEqual(self.send(responder, path=STAFF + "?view=audit").status, 200)
        self.assertEqual(self.proposal(responder, first, StaffRole.SECURITY).status, 403)
        self.assertEqual(self.revoke(responder, first).status, 204)
        with patch("django.utils.timezone.now", return_value=current.ends_at):
            self.assertEqual(self.send(responder).status, 401)
            self.assertIsNone(appointment(responder.uid))
            call_command("expire_staff_incidents", stdout=StringIO())
            call_command("expire_staff_incidents", stdout=StringIO())
        responder.user.refresh_from_db()
        self.assertFalse(responder.user.is_staff)
        self.assertFalse(StaffAppointment.objects.filter(user=responder.user).exists())
        self.assertEqual(
            StaffAudit.objects.filter(
                subject_id=responder.uid, action="emergency_expired", ticket=current.ticket
            ).count(),
            1,
        )
        with self.assertRaises(CommandError):
            self.bootstrap(first, second)

    def test_overlapping_approvals_commit_only_one_appointment_and_audit_event(self):
        first, second = self.managers()
        receiver = self.member()
        req = self.request_change(first, receiver)
        responses = parallel(
            lambda: self.approve(second, req).status, lambda: self.approve(second, req).status
        )
        self.assertEqual(responses, [204, 204])
        self.assertEqual(StaffAudit.objects.filter(request_id=req, action="appointed").count(), 1)

    def test_rollback_of_grant_binding_retires_only_privileged_grants_and_retains_audit(self):
        first, second = self.managers()
        listener = self.tokens_for(first, "openid qualification.read", rp=self.web)
        migrations = MigrationExecutor(connection)
        migrations.migrate([("bff", "0001_initial")])
        try:
            self.assertEqual(StaffAudit.objects.filter(action="bootstrap").count(), 2)
            self.assertEqual(
                self.web.bearer(urlsplit(self.web.resource).path, listener["access_token"]).status,
                200,
            )
            with self.assertRaisesRegex(RuntimeError, "Retain the (staff|lifecycle) schema"):
                MigrationExecutor(connection).migrate([("identity", "0004_social_identity")])
        finally:
            MigrationExecutor(connection).migrate([("bff", "0002_staff_access")])
        self.assertEqual(self.send(first).status, 401)
        self.assertEqual(self.send(second).status, 401)
        first.tokens = self.tokens_for(first)
        self.assertEqual(self.send(first).status, 200)

    def test_backup_code_session_cannot_step_into_staff_or_choose_a_new_factor(self):
        first, second = self.member(), self.member()
        self.bootstrap(first, second)
        recovery = self.call(
            "account/authenticators/recovery-codes", method="get", client=first.browser
        )
        self.assertEqual(recovery.status_code, 200)
        recovered = peer(csrf=True)
        self.assertEqual(
            self.call(
                "auth/login",
                {"email": first.user.email, "password": first.password},
                client=recovered,
            ).status_code,
            401,
        )
        self.assertEqual(
            self.call(
                "auth/2fa/authenticate",
                {"code": recovery.json()["data"]["unused_codes"][0]},
                client=recovered,
            ).status_code,
            200,
        )
        first.browser = recovered
        params = {**Transaction(self.admin).parameters(), "scope": "openid staff.read"}
        endpoint = self.endpoint("authorization_endpoint")
        self.assertEqual(recovered.get(endpoint, params, secure=True).status_code, 403)
        self.step(first)
        self.assertEqual(recovered.get(endpoint, params, secure=True).status_code, 403)
        self.activate(second)
        newly_enrolled = self.member()
        newly_enrolled.factor = first.factor
        self.assertEqual(self.proposal(second, newly_enrolled).status, 403)

    def test_linked_social_primary_does_not_satisfy_staff_assurance(self):
        from tests.social_provider_fixture import ProviderFixture

        member, other = self.member(), self.member()
        self.bootstrap(member, other)
        subject = str(uuid4())
        SocialAccount.objects.create(user=member.user, provider="google", uid=subject)
        upstream = ProviderFixture()
        central = peer(csrf=True)
        page = central.get("/accounts/login/", secure=True)
        with (
            override_settings(SOCIAL_REGISTRATIONS=upstream.registrations),
            patch("requests.adapters.HTTPAdapter.send", side_effect=upstream.send),
        ):
            start = central.post(
                "/accounts/google/login/",
                {"csrfmiddlewaretoken": str(page.context["csrf_token"])},
                secure=True,
                headers={"Origin": settings.AUTH_ISSUER},
            )
            self.assertEqual(start.status_code, 302)
            params = {k: v[0] for k, v in parse_qs(urlsplit(start["Location"]).query).items()}
            code = upstream.issue(
                params,
                "google",
                {"sub": subject, "email": member.user.email, "email_verified": True},
            )
            response = central.get(
                "/accounts/google/login/callback/",
                {"code": code, "state": params["state"]},
                secure=True,
            )
        # The approved social adapter already rejects public social sign-in for staff.
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("_auth_user_id", central.session)
        params = {**Transaction(self.admin).parameters(), "scope": "openid staff.read"}
        denied = central.get(self.endpoint("authorization_endpoint"), params, secure=True)
        self.assertEqual(denied.status_code, 302)
        self.assertEqual(urlsplit(denied["Location"]).path, "/accounts/login/")
        self.assertFalse(AdminProof.objects.filter(window__user=member.user).exists())

    def test_audit_pagination_redaction_and_bounded_query_cost(self):
        first, second = self.managers()
        auditor = self.member()
        self.appoint(first, second, auditor)
        self.activate(auditor, "openid staff.read")
        # Exercise the second page using synthetic minimal audit rows.
        StaffAudit.objects.bulk_create(
            [
                StaffAudit(
                    actor_id=first.uid, subject_id=first.uid, ticket=uuid4(), action="deprovisioned"
                )
                for _ in range(27)
            ]
        )
        api = peer()
        with CaptureQueriesContext(connection) as queries:
            page = api.get(
                STAFF,
                {"view": "audit"},
                secure=True,
                headers={"Authorization": "Bearer " + auditor.tokens["access_token"]},
            )
        self.assertEqual(page.status_code, 200)
        self.assertLessEqual(len(queries), 36)
        data = page.json()
        self.assertEqual(len(data["items"]), 25)
        follow = self.send(
            auditor, path=STAFF + "?view=audit&before=" + str(data["next_before"])
        ).json()
        self.assertTrue(
            {x["id"] for x in follow["items"]}.isdisjoint(x["id"] for x in data["items"])
        )
        self.assertEqual(
            set(data["items"][0]),
            {
                "id",
                "actor_id",
                "subject_id",
                "action",
                "role",
                "ticket",
                "request_id",
                "correlation_id",
                "created_at",
            },
        )
        self.assertEqual(page["Cache-Control"], "no-store, private")
        print(f"Staff audit first page: {len(queries)} database queries for 25 rows")

    def test_request_receipts_and_revocation_retries_preserve_newer_tenure(self):
        first, second = self.managers()
        target = self.member()
        key = uuid4()
        payload = {
            "operation": "propose",
            "role": "audit",
            "subject": str(target.uid),
            "factor": target.factor,
            "ticket": str(uuid4()),
        }
        created = self.send(first, payload, key=key)
        self.assertEqual(created.status, 201)
        self.assertEqual(self.send(first, payload, key=key).json(), created.json())
        changed = self.send(first, {**payload, "role": "billing"}, key=key)
        self.assertEqual(changed.status, 409)
        self.assertEqual(changed.json()["error"]["code"], "idempotency_conflict")
        review = self.send(second, path=created.headers["Location"])
        self.assertEqual(review.status, 200)
        self.assertEqual(review.json()["subject"], str(target.uid))
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffAccessRequest.objects.filter(pk=created.json()["request"]).update(role="billing")
        self.assertEqual(self.approve(second, created.json()["request"]).status, 204)
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffAppointment.objects.filter(user=target.user).update(role="security")
        revoke = {"operation": "deprovision", "subject": str(target.uid), "ticket": str(uuid4())}
        removal_key = uuid4()
        self.assertEqual(self.send(first, revoke, key=removal_key).status, 204)
        self.appoint(first, second, target)
        self.assertEqual(self.send(first, revoke, key=removal_key).status, 204)
        self.assertIsNotNone(appointment(target.uid))
        self.assertEqual(
            StaffAudit.objects.filter(subject_id=target.uid, action="deprovisioned").count(), 1
        )
        from django.db import OperationalError

        with patch(
            "tests.staff_access.views.bearer_proof", side_effect=OperationalError("fixture outage")
        ):
            down = self.send(second)
        self.assertEqual(down.status, 503)
        self.assertEqual(down.json()["error"]["code"], "temporarily_unavailable")
        self.assertEqual(self.send(second).status, 200)

    def test_staff_write_throttle_uses_separate_authenticated_user_budgets(self):
        first, second = self.managers()
        initial_count = StaffAudit.objects.count()
        invalid = {"operation": "unknown"}
        for _ in range(30):
            self.assertEqual(self.send(first, invalid).status, 400)
        denied = self.send(first, invalid)
        self.assertEqual(denied.status, 429)
        self.assertEqual(denied.json()["error"]["code"], "rate_limited")
        self.assertGreater(int(denied.headers["Retry-After"]), 0)
        self.assertEqual(self.send(second, invalid).status, 400)
        self.assertEqual(StaffAudit.objects.count(), initial_count)

    def test_reserved_sensitive_actions_need_the_right_role_object_and_oauth_scope(self):
        from oauth2_provider.models import get_application_model

        first, second = self.managers()
        app = get_application_model().objects.get(client_id=self.admin.id)
        for role, permitted in (
            (StaffRole.EXPORT, Capability.EXPORT),
            (StaffRole.MODERATION, Capability.MODERATE),
            (StaffRole.OPERATIONS, Capability.DESTRUCTIVE),
        ):
            member = self.member()
            self.appoint(first, second, member, role)
            self.activate(member, "openid staff.read staff.action")
            token = refresh_record(member.tokens["refresh_token"], app).access_token
            self.assertEqual(
                platform_actor(token, permitted, authorize_target=lambda uid: uid == member.uid),
                member.uid,
            )
            with self.assertRaises(PermissionDenied):
                platform_actor(token, permitted, authorize_target=lambda uid: uid == first.uid)
            with self.assertRaises(PermissionDenied):
                platform_actor(token, Capability.BILLING, authorize_target=lambda uid: True)


class EditorialAuthorityChecks(StaffFixture):
    def test_staff_action_needs_explicit_live_platform_publication_rights(self):
        from oauth2_provider.models import get_application_model

        from config.catalogue import platform_editor, recheck_publication
        from config.publish_catalogue import run
        from domains.content.commands import Schedule, ShowDraft
        from domains.content.models import State
        from domains.content.services import Target, create_platform, release, release_due

        from .issuer import bearer_proof, live_proof

        first, second = self.managers()
        member = self.member()
        self.appoint(first, second, member, StaffRole.OPERATIONS)
        self.activate(member, "openid staff.read staff.action")
        app = get_application_model().objects.get(client_id=self.admin.id)
        token = refresh_record(member.tokens["refresh_token"], app).access_token
        proof = bearer_proof(token, "staff.action")
        editor = platform_editor(proof, lambda pk: live_proof(pk, "staff.action"))
        draft = ShowDraft("club-news", "Club news", "en")
        with self.assertRaises(PermissionDenied):
            create_platform(editor, draft, key=uuid4())

        permission = Permission.objects.get(
            content_type__app_label="content", codename="publish_catalogue"
        )
        member.user.user_permissions.add(permission)
        locked = platform_editor(proof, lambda pk: None)
        with self.assertRaises(PermissionDenied):
            create_platform(locked, draft, key=uuid4())
        show = create_platform(editor, draft, key=uuid4())
        instant = timezone.now() + timedelta(hours=1)
        scheduled = release(
            editor,
            Target.of(show),
            rights_ticket=uuid4(),
            schedule=Schedule(instant, "UTC"),
        )
        member.user.user_permissions.remove(permission)
        member.user.user_permissions.add(permission)
        next_show = create_platform(editor, ShowDraft("rounds", "Rounds", "en"), key=uuid4())
        release(
            editor,
            Target.of(next_show),
            rights_ticket=uuid4(),
            schedule=Schedule(instant, "UTC"),
        )
        with patch("django.utils.timezone.now", return_value=instant):
            with self.assertRaises(PermissionDenied):
                release_due(Target.of(scheduled), recheck_publication)
            self.assertEqual(run(), (1, 1))
            self.assertEqual(run(), (0, 1))
        next_show.refresh_from_db()
        self.assertEqual(next_show.status, State.PUBLISHED)
        scheduled.refresh_from_db()
        self.assertEqual(scheduled.status, State.SCHEDULED)
        self.assertEqual(self.revoke(first, member).status, 204)
        with self.assertRaises(PermissionDenied):
            create_platform(editor, draft, key=uuid4())


class FootballAuthorityChecks(StaffFixture):
    def test_curation_requires_current_proof_and_distinct_direct_grant(self):
        from oauth2_provider.models import get_application_model

        from config.catalogue import platform_editor
        from config.football import football_editor
        from domains.content.commands import ShowDraft
        from domains.content.services import Target, create_platform
        from domains.football.editorial import Edit, correct, link
        from domains.football.facts import Record, RegionData
        from domains.football.imports import accept

        from .issuer import bearer_proof, live_proof

        first, second = self.managers()
        member = self.member()
        self.appoint(first, second, member, StaffRole.OPERATIONS)
        self.activate(member, "openid staff.read staff.action")
        app = get_application_model().objects.get(client_id=self.admin.id)
        token = refresh_record(member.tokens["refresh_token"], app).access_token
        proof = bearer_proof(token, "staff.action")
        editor = football_editor(proof, lambda pk: live_proof(pk, "staff.action"))
        region = accept("wire", Record("1", 1, timezone.now(), RegionData("West")))
        edit = Edit(region.pk, region.version, uuid4())
        with self.assertRaises(PermissionDenied):
            correct(editor, edit, name="Central")
        permission = Permission.objects.get(
            content_type__app_label="football", codename="curate_football"
        )
        member.user.user_permissions.add(permission)
        with self.assertRaises(PermissionDenied):
            correct(football_editor(proof, lambda pk: None), edit, name="Central")
        result = correct(editor, edit, name="Central")
        self.assertEqual(result.corrections.get().actor_id, member.uid)
        edit = Edit(result.pk, result.version, uuid4())
        publisher = platform_editor(proof, lambda pk: live_proof(pk, "staff.action"))
        publish_right = Permission.objects.get(
            content_type__app_label="content", codename="publish_catalogue"
        )
        member.user.user_permissions.add(publish_right)
        show = create_platform(publisher, ShowDraft("local", "Local", "en"), key=uuid4())
        member.user.user_permissions.remove(publish_right)
        with self.assertRaises(PermissionDenied):
            link(editor, edit, publisher, Target.of(show), linked=True)
        member.user.user_permissions.add(publish_right)
        result = link(editor, edit, publisher, Target.of(show), linked=True)
        self.assertEqual(result.links.get().show_id, show.pk)
        edit = Edit(result.pk, result.version, uuid4())
        member.user.user_permissions.remove(permission)
        with self.assertRaises(PermissionDenied):
            correct(editor, edit, name="South")
        member.user.user_permissions.add(permission)
        self.assertEqual(self.revoke(first, member).status, 204)
        with self.assertRaises(PermissionDenied):
            correct(editor, edit, name="South")


class MediaAuthorityChecks(StaffFixture):
    def test_media_requires_live_publication_and_storage_permissions(self):
        from types import SimpleNamespace

        from oauth2_provider.models import get_application_model

        from config.catalogue import platform_editor
        from config.media import media_editor
        from domains.content.commands import ShowDraft
        from domains.content.services import Target, create_platform
        from domains.media.intents import reserve
        from domains.media.models import Access, Kind, Role
        from domains.media.ports import Upload

        from .issuer import bearer_proof, live_proof

        first, second = self.managers()
        member = self.member()
        self.appoint(first, second, member, StaffRole.OPERATIONS)
        self.activate(member, "openid staff.read staff.action")
        app = get_application_model().objects.get(client_id=self.admin.id)
        token = refresh_record(member.tokens["refresh_token"], app).access_token
        proof = bearer_proof(token, "staff.action")
        editor = media_editor(proof, lambda pk: live_proof(pk, "staff.action"))
        publisher = platform_editor(proof, lambda pk: live_proof(pk, "staff.action"))
        publish_right = Permission.objects.get(
            content_type__app_label="content", codename="publish_catalogue"
        )
        member.user.user_permissions.add(publish_right)
        show = create_platform(publisher, ShowDraft("studio", "Studio", "en"), key=uuid4())
        storage = SimpleNamespace(namespace="test")
        spec = Upload(Kind.AUDIO, Role.MASTER, Access.PRIVATE, "audio/mpeg", 32, "a" * 64)
        key = uuid4()

        def create(resolver):
            return reserve(resolver, Target.of(show), spec, key=key, store=storage)

        with self.assertRaises(PermissionDenied):
            create(editor)
        permission = Permission.objects.get(
            content_type__app_label="media", codename="manage_media"
        )
        member.user.user_permissions.add(permission)
        self.assertEqual(create(editor).actor_id, member.uid)
        with self.assertRaises(PermissionDenied):
            create(media_editor(proof, lambda pk: None))
        member.user.user_permissions.remove(permission)
        with self.assertRaises(PermissionDenied):
            create(editor)
        member.user.user_permissions.add(permission)
        member.user.user_permissions.remove(publish_right)
        with self.assertRaises(PermissionDenied):
            create(editor)
        member.user.user_permissions.add(publish_right)
        self.assertEqual(self.revoke(first, member).status, 204)
        with self.assertRaises(PermissionDenied):
            create(editor)
