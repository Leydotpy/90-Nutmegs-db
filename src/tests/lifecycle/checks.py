from time import monotonic
from urllib.parse import urlsplit

import jwt
from allauth.mfa.models import Authenticator
from allauth.usersessions.models import UserSession
from django.conf import settings

from domains.identity.lifecycle import reconcile
from domains.identity.models import ErasureRequest, StaffAppointment, StatusAction
from domains.identity.services import set_account_status
from tests.identity_fixtures import status_operator
from tests.oidc_toolkit.fixtures import Transaction
from tests.oidc_toolkit.models import GrantWindow
from tests.staff_access.checks import StaffFixture
from tests.test_public_accounts import parallel


class LifecycleIssuerChecks(StaffFixture):
    def test_global_logout_ends_listener_studio_and_privileged_admin_access(self):
        _, staff = self.managers()
        self.browser, self.user = staff.browser, staff.user
        grants = []
        for rp in (self.web, self.studio, self.admin):
            self.enter(rp)
            proof = self.get(rp, "/api/proof")
            self.assertEqual(proof.status_code, 200)
            self.assertEqual(proof.json(), {"sub": str(staff.uid)})
            session = self.stored(rp)
            grants.append((rp, session.access, session.refresh))

        csrf = self.stored(self.studio).csrf
        prompt = self.post(self.studio, "/auth/logout/global", csrf)
        self.assertEqual(prompt.status_code, 303)
        confirm = self.browser.get(prompt["Location"], secure=True)
        self.assertEqual(confirm.status_code, 200)
        start = monotonic()
        end = self.submit(self.endpoint("end_session_endpoint"), confirm, {"allow": "Logout"})
        self.assertEqual(end.status_code, 302)
        self.assertEqual(self.get(self.studio, end["Location"]).json(), {"signed_out": True})
        self.assertNotIn("_auth_user_id", self.browser.session)
        for rp, access, refresh in grants:
            self.assertEqual(self.get(rp, "/api/proof").status_code, 401)
            self.assertEqual(self.resource(rp, access).status_code, 401)
            self.assertEqual(self.refresh(rp, refresh).status, 400)
        elapsed = monotonic() - start
        self.assertLess(elapsed, 60)
        print(f"Global logout through access and renewal denial on three BFFs: {elapsed:.3f}s")

    def test_suspension_revokes_three_bffs_devices_code_and_refresh_through_reactivation(self):
        _, person = self.managers()
        self.browser, self.user = person.browser, person.user
        clients = (self.web, self.studio, self.admin)
        saved = []
        for rp in clients:
            self.enter(rp)
            held = self.stored(rp)
            saved.append((rp, held.access, held.refresh))
        flow = Transaction(self.web)
        pending = flow.read_callback(self.consent(flow))
        operator = status_operator()
        operator.is_superuser = True
        operator.save(update_fields=["is_superuser"])
        start = monotonic()
        set_account_status(actor=operator, user_id=person.uid, action=StatusAction.SUSPEND)
        for rp in clients:
            self.assertEqual(self.get(rp, "/api/proof").status_code, 401)
        elapsed = monotonic() - start
        self.assertLess(elapsed, 60)
        print(f"Suspension through denial on all three BFFs: {elapsed:.3f}s")
        self.assertFalse(GrantWindow.objects.filter(user=person.user).exists())
        self.assertFalse(StaffAppointment.objects.filter(user=person.user).exists())
        self.assertFalse(UserSession.objects.filter(user=person.user).exists())
        self.assertTrue(
            set_account_status(actor=operator, user_id=person.uid, action=StatusAction.ACTIVATE)
        )
        self.assertEqual(flow.exchange(self.endpoint("token_endpoint"), pending).status, 400)
        self.assertEqual(
            self.browser.get("/_allauth/browser/v1/auth/session", secure=True).status_code, 401
        )
        for rp, access, refresh in saved:
            self.assertEqual(self.resource(rp, access).status_code, 401)
            self.assertEqual(self.refresh(rp, refresh).status, 400)

    def test_deletion_ends_central_and_bff_access_and_removes_enrolled_factor(self):
        member = self.member()
        for rp in (self.web, self.studio):
            self.enter(rp)
        retained = self.stored(self.web).refresh
        self.step(member)
        answer = self.call("account/deletion", {})
        self.assertEqual(answer.status_code, 202)
        self.assertFalse(Authenticator.objects.filter(user=member.user).exists())
        self.assertFalse(GrantWindow.objects.filter(user=member.user).exists())
        for rp in (self.web, self.studio):
            self.assertEqual(self.get(rp, "/api/proof").status_code, 401)
        self.assertEqual(self.refresh(self.web, retained).status, 400)
        case = ErasureRequest.objects.get(pk=answer.json()["request_id"])
        self.assertFalse(reconcile(case.pk))
        self.assertFalse(self.browser.session.get("_auth_user_id"))

    def test_refresh_racing_suspension_cannot_reanimate_a_grant(self):
        member = self.member()
        tokens = self.tokens_for(member, "openid qualification.read", rp=self.web)
        operator = status_operator()
        renewal, suspended = parallel(
            lambda: self.refresh(self.web, tokens["refresh_token"]),
            lambda: set_account_status(
                actor=operator, user_id=member.uid, action=StatusAction.SUSPEND
            ),
        )
        self.assertTrue(suspended)
        self.assertIn(renewal.status, (200, 400))
        set_account_status(actor=operator, user_id=member.uid, action=StatusAction.ACTIVATE)
        for generation in [tokens] + ([renewal.json()] if renewal.status == 200 else []):
            self.assertEqual(self.refresh(self.web, generation["refresh_token"]).status, 400)
            self.assertEqual(self.resource(self.web, generation["access_token"]).status_code, 401)

    def test_foreign_issuer_credentials_cannot_authorize_any_resource_or_erasure(self):
        from cryptography.hazmat.primitives.asymmetric import rsa

        foreign = jwt.encode(
            {"iss": "https://clerk-fixture.example.test", "sub": "legacy-123", "aud": self.web.id},
            rsa.generate_private_key(public_exponent=65537, key_size=2048),
            algorithm="RS256",
        )
        for rp in (self.web, self.studio, self.admin):
            self.assertEqual(rp.bearer(urlsplit(rp.resource).path, foreign).status, 401)
        response = self.browser.post(
            "/_allauth/browser/v1/account/deletion",
            {},
            content_type="application/json",
            secure=True,
            headers={
                "Origin": settings.AUTH_ISSUER,
                "X-CSRFToken": self.browser.cookies[settings.CSRF_COOKIE_NAME].value,
                "Authorization": "Bearer " + foreign,
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(ErasureRequest.objects.exists())
