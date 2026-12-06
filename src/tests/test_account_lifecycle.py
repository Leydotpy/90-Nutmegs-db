from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import UUID, uuid4

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.auth import HASH_SESSION_KEY
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from psycopg import sql

from domains.events.models import EventRecord
from domains.identity.lifecycle import LifecycleConflict, acknowledge, reconcile, set_hold
from domains.identity.models import (
    ErasureRequest,
    IdentityHold,
    LifecycleChange,
    Profile,
    StatusAction,
    User,
)
from domains.identity.services import set_account_status
from nutmegs.contracts.v1 import services_pb2 as wire
from tests.identity_fixtures import status_operator
from tests.lifecycle.legacy import Proof, Reference, Source, rehearse
from tests.test_public_accounts import ROOT, browser, parallel, post, verified


class LifecycleBrowserTests(TestCase):
    def setUp(self):
        self.user, self.password = verified()
        self.browser = browser()
        response = post(self.browser, "auth/login", email=self.user.email, password=self.password)
        self.assertEqual(response.status_code, 200)

    def prove(self):
        self.assertEqual(
            post(self.browser, "auth/reauthenticate", password=self.password).status_code, 200
        )

    def test_owner_origin_csrf_fresh_proof_and_rate_boundary(self):
        path = ROOT + "account/deletion"
        self.assertEqual(self.browser.get(path).status_code, 405)
        self.assertEqual(
            self.browser.post(
                path, {}, content_type="application/json", HTTP_ORIGIN="https://other.example"
            ).status_code,
            403,
        )
        real_csrf = Client(enforce_csrf_checks=True, HTTP_HOST="localhost:8010")
        real_csrf.cookies = self.browser.cookies.copy()
        self.assertEqual(real_csrf.post(path, {}, content_type="application/json").status_code, 403)
        self.assertEqual(
            self.browser.post(
                path, {}, content_type="application/json", HTTP_AUTHORIZATION="Bearer fixture"
            ).status_code,
            401,
        )
        self.assertEqual(
            post(self.browser, "account/deletion", user_id=str(uuid4())).status_code, 400
        )
        self.assertEqual(post(self.browser, "account/deletion").status_code, 401)
        self.prove()
        with patch(
            "domains.identity.account_state.timezone.now",
            return_value=timezone.now() + timedelta(minutes=5, seconds=1),
        ):
            self.assertEqual(post(self.browser, "account/deletion").status_code, 401)
        self.assertFalse(ErasureRequest.objects.exists())
        for _ in range(2):
            self.assertEqual(post(self.browser, "account/deletion", owner="x").status_code, 400)
        self.assertEqual(post(self.browser, "account/deletion").status_code, 429)

    def test_privileged_account_requires_retirement_before_self_service(self):
        User.objects.filter(pk=self.user.pk).update(is_staff=True)
        self.prove()
        response = post(self.browser, "account/deletion")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(ErasureRequest.objects.exists())

    def test_atomic_invalidation_and_redacted_event(self):
        operator = status_operator()
        session_key = self.browser.session.session_key
        old_hash = self.browser.session[HASH_SESSION_KEY]
        with patch("domains.identity.lifecycle.enqueue", side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):
                set_account_status(
                    actor=operator, user_id=self.user.pk, action=StatusAction.SUSPEND
                )
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertEqual(self.user.get_session_auth_hash(), old_hash)
        ref = uuid4()
        self.assertTrue(
            set_account_status(
                actor=operator,
                user_id=self.user.pk,
                action=StatusAction.SUSPEND,
                correlation_id=ref,
            )
        )
        self.assertFalse(
            set_account_status(actor=operator, user_id=self.user.pk, action=StatusAction.SUSPEND)
        )
        self.assertTrue(
            set_account_status(actor=operator, user_id=self.user.pk, action=StatusAction.ACTIVATE)
        )
        self.assertFalse(Session.objects.filter(pk=session_key).exists())
        self.assertEqual(self.browser.get(ROOT + "auth/session").status_code, 401)
        self.assertEqual(
            post(
                self.browser, "auth/login", email=self.user.email, password=self.password
            ).status_code,
            200,
        )
        events = list(EventRecord.objects.filter(producer="django.identity").order_by("sequence"))
        decoded = [wire.Event.FromString(e.frame_bytes()) for e in events]
        self.assertEqual([e.aggregate_version for e in decoded], [1, 2, 3])
        self.assertEqual(
            [e.identity_lifecycle.state for e in decoded],
            [wire.ACTIVE, wire.SUSPENDED, wire.ACTIVE],
        )
        self.assertEqual(decoded[1].correlation_id, str(ref))
        self.assertEqual([f.name for f, _ in decoded[1].identity_lifecycle.ListFields()], ["state"])
        decision = LifecycleChange.objects.get(event_id=decoded[1].event_id)
        self.assertEqual((decision.actor_id, decision.correlation_id), (operator.pk, ref))
        for record in events:
            self.assertNotIn(self.user.email.encode(), record.frame_bytes())
            self.assertNotIn(self.password.encode(), record.frame_bytes())
        with self.assertRaises(IntegrityError), transaction.atomic():
            LifecycleChange.objects.filter(pk=decision.pk).update(state="ACTIVE")
        with self.assertRaises(IntegrityError), transaction.atomic():
            decision.delete()

    def test_local_erasure_releases_address_and_waits_for_recipients(self):
        old_email = self.user.email
        Profile.objects.create(user=self.user, display_name="Erase this profile")
        SocialAccount.objects.create(user=self.user, provider="google", uid="synthetic-social-sub")
        entry = LogEntry.objects.create(
            user=self.user, object_repr=old_email, change_message="private history", action_flag=1
        )
        self.prove()
        response = post(self.browser, "account/deletion")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(set(response.json()), {"request_id", "state", "due_at"})
        self.assertEqual(post(self.browser, "account/deletion").status_code, 401)
        case = ErasureRequest.objects.get(pk=response.json()["request_id"])
        self.assertEqual(case.due_at - case.requested_at, timedelta(days=30))
        self.assertTrue(
            LifecycleChange.objects.filter(event_id=case.pk, state="DELETION_PENDING").exists()
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active or self.user.has_usable_password())
        self.assertFalse(SocialAccount.objects.filter(user=self.user).exists())
        self.assertFalse(reconcile(case.pk))
        self.user.refresh_from_db()
        self.assertTrue(self.user.email.endswith("@erased.invalid"))
        self.assertFalse(
            EmailAddress.objects.filter(user=self.user).exists()
            or Profile.objects.filter(user=self.user).exists()
        )
        entry.refresh_from_db()
        self.assertEqual((entry.object_repr, entry.change_message), ("[redacted]", ""))
        self.assertFalse(reconcile(case.pk))
        self.assertEqual(verified(old_email)[0].is_active, True)
        with self.assertRaises(LifecycleConflict):
            set_account_status(
                actor=status_operator(), user_id=self.user.pk, action=StatusAction.ACTIVATE
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=self.user.pk).update(is_active=True)
        with self.assertRaises(PermissionDenied):
            acknowledge(case.pk, "listener-bff", uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            case.recipients.update(acknowledged_at=timezone.now(), evidence_id=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            ErasureRequest.objects.filter(pk=case.pk).update(completed_at=timezone.now())
        with self.assertRaisesRegex(RuntimeError, "Retain the lifecycle schema"):
            MigrationExecutor(connection).migrate([("identity", "0005_staff_access")])

    @contextmanager
    def database_role(self, name):
        # Temporary roles and grants roll back with this TestCase's outer transaction.
        with connection.cursor() as c:
            c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", [name])
            if not c.fetchone():
                c.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(name)))
                if name == "nutmegs_privacy_hold":
                    c.execute(
                        sql.SQL(
                            "GRANT SELECT ON identity_user,identity_erasurerequest,identity_profile,identity_identityhold TO {}"
                        ).format(sql.Identifier(name))
                    )
                    c.execute(
                        sql.SQL(
                            "GRANT INSERT,UPDATE(released_at) ON identity_identityhold TO {}"
                        ).format(sql.Identifier(name))
                    )
                else:
                    c.execute(
                        sql.SQL(
                            "GRANT SELECT, UPDATE(evidence_id,acknowledged_at) ON identity_erasurerecipient TO {}"
                        ).format(sql.Identifier(name))
                    )
            c.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(name)))
        try:
            yield
        finally:
            with connection.cursor() as c:
                c.execute("RESET ROLE")

    def test_scoped_hold_and_authenticated_independent_cleanup_receipts(self):
        ticket, due = uuid4(), timezone.now() + timedelta(days=60)
        profile = Profile.objects.create(user=self.user, display_name="erase independently")
        with self.assertRaises(PermissionDenied):
            set_hold(self.user.pk, IdentityHold.Scope.CONTACT, ticket, due)
        with self.database_role("nutmegs_privacy_hold"):
            set_hold(self.user.pk, IdentityHold.Scope.CONTACT, ticket, due)
        self.prove()
        response = post(self.browser, "account/deletion")
        self.assertEqual(response.status_code, 202)
        case = ErasureRequest.objects.get(pk=response.json()["request_id"])
        self.assertFalse(reconcile(case.pk))
        self.assertFalse(Profile.objects.filter(pk=profile.pk).exists())
        self.assertTrue(EmailAddress.objects.filter(user=self.user, email=self.user.email).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            ErasureRequest.objects.filter(pk=case.pk).update(identity_erased_at=timezone.now())
        for owner in settings.IDENTITY_ERASURE_RECIPIENTS:
            evidence = uuid4()
            with self.database_role("nutmegs_erasure_" + owner.replace("-", "_")):
                with self.assertRaises(PermissionDenied):
                    acknowledge(case.pk, "different-owner", uuid4())
                acknowledge(case.pk, owner, evidence)
                acknowledge(case.pk, owner, evidence)
                with self.assertRaises(LifecycleConflict):
                    acknowledge(case.pk, owner, uuid4())
        self.assertFalse(reconcile(case.pk))
        with self.database_role("nutmegs_privacy_hold"):
            set_hold(self.user.pk, IdentityHold.Scope.CONTACT, ticket, release=True)
        message = StringIO()
        call_command(
            "process_account_erasure", "reconcile", "--request", str(case.pk), stdout=message
        )
        self.assertEqual(message.getvalue().strip(), "completed")
        self.assertTrue(reconcile(case.pk))
        self.assertEqual(
            list(
                LifecycleChange.objects.filter(subject_id=self.user.pk)
                .order_by("version")
                .values_list("state", flat=True)
            ),
            ["ACTIVE", "DELETION_PENDING", "DELETED"],
        )
        self.assertEqual(
            EventRecord.objects.filter(
                producer="django.identity", aggregate_id=self.user.pk
            ).count(),
            3,
        )


class ConcurrentLifecycleTests(TransactionTestCase):
    def test_backfill_preserves_stock_session_bytes_and_retires_only_the_subject(self):
        from django.contrib.sessions.backends.db import SessionStore as StockStore

        from domains.identity.models import SessionOwner

        user, _ = verified()
        executor = MigrationExecutor(connection)
        executor.migrate([("identity", "0005_staff_access")])
        keys = []
        try:
            for data in (
                {"_auth_user_id": str(user.pk), "_auth_user_hash": user.get_session_auth_hash()},
                {"identity_proof_reset": [str(user.pk), user.email, user.get_session_auth_hash()]},
                {"account_login": {"user_pk": str(user.pk)}},
                {"unrelated": "anonymous"},
            ):
                store = StockStore()
                store.update(data)
                store.create()
                keys.append(store.session_key)
            original = dict(Session.objects.values_list("pk", "session_data"))
        finally:
            MigrationExecutor(connection).migrate([("identity", "0006_account_lifecycle")])
        self.assertEqual(original, dict(Session.objects.values_list("pk", "session_data")))
        self.assertSetEqual(
            set(
                SessionOwner.objects.filter(subject_id=user.pk).values_list("session_id", flat=True)
            ),
            set(keys[:3]),
        )
        set_account_status(actor=status_operator(), user_id=user.pk, action=StatusAction.SUSPEND)
        self.assertEqual(list(Session.objects.values_list("pk", flat=True)), keys[3:])

    def test_competing_suspensions_commit_one_outbox_record(self):
        user, _ = verified()
        a, b = status_operator(), status_operator()
        results = parallel(
            *(
                lambda actor=op: set_account_status(
                    actor=actor, user_id=user.pk, action=StatusAction.SUSPEND
                )
                for op in (a, b)
            )
        )
        self.assertCountEqual(results, [True, False])
        self.assertEqual(LifecycleChange.objects.filter(subject_id=user.pk).count(), 1)
        self.assertEqual(EventRecord.objects.filter(aggregate_id=user.pk).count(), 1)


class LegacyRehearsalTests(TestCase):
    def test_two_pass_reconciliation_and_transactional_rollback(self):
        issuer = "https://legacy.example.test"
        alice, bob, third = (UUID(int=i) for i in (1, 2, 3))
        rows = (
            Source("p1", "s1", "A@example.org", (("google", "fixture-a"),), ("r6",)),
            Source("p2", "s2", "b@example.org"),
            Source("p3", "s3", "same@example.org"),
            Source("p4", "s4", "SAME@example.org"),
            Source("p5", "", "local@example.org"),
            Source("p6", "s6", None),
        )
        proof = Proof(issuer, "s1", "p1", alice)
        refs = tuple(
            Reference(*r)
            for r in (
                ("r1", "p1", "membership"),
                ("r2", "p1", "entitlement"),
                ("r3", "p1", "staff"),
                ("r4", "unseen", "membership"),
                ("r5", "p3", "ownership"),
                ("r6", "p1", "consent"),
            )
        )
        inputs = dict(
            issuer=issuer,
            rows=rows,
            proofs=[proof],
            target_emails={
                alice: "a@example.org",
                bob: "b@example.org",
                third: "known@example.org",
            },
            references=refs,
            validated_refs={("r2", "p1", "entitlement"), ("r6", "p1", "consent")},
        )
        first = rehearse(**inputs)
        self.assertEqual(first.links, (proof,))
        self.assertEqual(
            Counter(reason for _, reason in first.quarantine),
            {
                "independent_recovery_required": 2,
                "shared_verified_contact": 2,
                "missing_source_key": 1,
            },
        )
        self.assertEqual(
            dict(first.references),
            {
                "r1": "owner_validation_required",
                "r2": "eligible_for_domain_review",
                "r3": "new_appointment_and_mfa_required",
                "r4": "orphan",
                "r5": "quarantined_owner",
                "r6": "eligible_for_domain_review",
            },
        )
        second = rehearse(**{**inputs, "rows": list(reversed(rows))}, existing=first.links)
        self.assertEqual(first.fingerprint(), second.fingerprint())
        with connection.cursor() as c:
            with transaction.atomic():
                c.execute(
                    "CREATE TEMP TABLE dj06h_crosswalk (issuer text, subject text, legacy_pk text, target uuid UNIQUE NOT NULL, PRIMARY KEY(issuer,subject), UNIQUE(issuer,legacy_pk)) ON COMMIT DROP"
                )
                c.execute(
                    "CREATE FUNCTION pg_temp.keep_mapping() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'immutable crosswalk' USING ERRCODE='23514'; END $$"
                )
                c.execute(
                    "CREATE TRIGGER fixed_mapping BEFORE UPDATE ON dj06h_crosswalk FOR EACH ROW EXECUTE FUNCTION pg_temp.keep_mapping()"
                )
                for plan in (first, second):
                    for p in plan.links:
                        c.execute(
                            "INSERT INTO dj06h_crosswalk VALUES (%s,%s,%s,%s) ON CONFLICT (issuer,subject) DO NOTHING",
                            (p.issuer, p.subject, p.legacy_pk, p.user_id),
                        )
                        c.execute(
                            "SELECT legacy_pk,target FROM dj06h_crosswalk WHERE issuer=%s AND subject=%s",
                            (p.issuer, p.subject),
                        )
                        self.assertEqual(c.fetchone(), (p.legacy_pk, p.user_id))
                with self.assertRaises(IntegrityError), transaction.atomic():
                    c.execute(
                        "UPDATE dj06h_crosswalk SET target=%s WHERE subject=%s",
                        (bob, proof.subject),
                    )
                c.execute("SELECT count(*) FROM dj06h_crosswalk")
                self.assertEqual(c.fetchone()[0], 1)
                transaction.set_rollback(True)
            c.execute("SELECT to_regclass('pg_temp.dj06h_crosswalk')")
            self.assertIsNone(c.fetchone()[0])
        self.assertFalse(User.objects.exists())
        print(
            "Clerk fixture reconciliation: 6 source rows, 1 mapped, 5 quarantined, 1 orphan; replay digest",
            first.fingerprint(),
        )

    def test_ambiguous_sources_social_links_targets_and_retained_crosswalk(self):
        issuer = "https://legacy.example.test"
        a, b = uuid4(), uuid4()
        rows = (Source("p1", "s1", "one@example.org"), Source("p2", "s2", "two@example.org"))
        proofs = (Proof(issuer, "s1", "p1", a), Proof(issuer, "s2", "p2", b))
        inputs = dict(
            issuer=issuer,
            rows=rows,
            proofs=proofs,
            target_emails={a: "one@example.org", b: "two@example.org"},
            references=(),
            validated_refs=set(),
        )
        for changed in (
            {"rows": [rows[0], replace(rows[1], subject="s1")]},
            {"rows": [replace(row, social=(("apple", "collision"),)) for row in rows]},
            {"proofs": [proofs[0], replace(proofs[1], user_id=a)]},
            {"proofs": [replace(p, issuer="https://foreign.example.test") for p in proofs]},
            {"target_emails": {b: "one@example.org", a: "two@example.org"}},
        ):
            self.assertFalse(rehearse(**{**inputs, **changed}).links)
        conflicted = rehearse(**inputs, existing=(replace(proofs[0], user_id=b),))
        self.assertFalse(conflicted.links)
        with self.assertRaises(TypeError):
            Source("p1", "s1", "one@example.org", password_hash=None)
