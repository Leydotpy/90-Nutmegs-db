import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.auth import authenticate
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from domains.identity.models import AccountStatusChange, Profile, StatusAction, User
from domains.identity.selectors import account_for_subject, active_account
from domains.identity.services import set_account_status, update_own_profile
from tests.identity_fixtures import account, status_operator


class AccountFoundationTests(TestCase):
    def test_profile_changes_are_owner_only_and_carry_no_authority(self):
        user = account("staff@example.org")
        operator = status_operator()
        self.assertFalse(Profile.objects.exists())
        profile = update_own_profile(
            actor=user, display_name="Platform administrator", time_zone="Africa/Lagos"
        )
        self.assertEqual(profile.pk, user.pk)
        self.assertFalse(Profile.objects.filter(user=operator).exists())
        with self.assertRaises(ValidationError):
            update_own_profile(actor=user, display_name="Rejected", time_zone="not-a-time-zone")
        profile.refresh_from_db()
        self.assertEqual(
            (profile.display_name, profile.time_zone), ("Platform administrator", "Africa/Lagos")
        )
        user.refresh_from_db()
        self.assertFalse(
            user.is_staff or user.is_superuser or user.has_perm("identity.manage_account_status")
        )
        self.assertTrue(operator.has_perm("identity.manage_account_status"))
        self.assertFalse(operator.has_perm("identity.manage_account_status", profile))
        set_account_status(actor=operator, user_id=user.pk, action=StatusAction.SUSPEND)
        with self.assertRaises(PermissionDenied):
            update_own_profile(actor=user, display_name="stale session", time_zone="UTC")

    def test_status_decisions_are_atomic_idempotent_and_minimal(self):
        operator, user, ref = status_operator(), account(), uuid4()
        with self.assertRaises(RuntimeError), transaction.atomic():
            set_account_status(actor=operator, user_id=user.pk, action=StatusAction.SUSPEND)
            raise RuntimeError("rollback")
        self.assertIsNotNone(active_account(user.pk))
        self.assertFalse(AccountStatusChange.objects.exists())
        self.assertTrue(
            set_account_status(
                actor=operator, user_id=user.pk, action=StatusAction.SUSPEND, correlation_id=ref
            )
        )
        self.assertFalse(
            set_account_status(actor=operator, user_id=user.pk, action=StatusAction.SUSPEND)
        )
        change = AccountStatusChange.objects.values().get()
        self.assertEqual(
            set(change), {"id", "actor_id", "subject_id", "action", "correlation_id", "created_at"}
        )
        self.assertEqual(
            (change["actor_id"], change["subject_id"], change["action"], change["correlation_id"]),
            (operator.pk, user.pk, "suspend", ref),
        )
        self.assertIsNone(active_account(user.pk))
        self.assertTrue(
            set_account_status(actor=operator, user_id=user.pk, action=StatusAction.ACTIVATE)
        )
        self.assertEqual(active_account(user.pk), user)
        self.assertEqual(
            list(AccountStatusChange.objects.order_by("id").values_list("action", flat=True)),
            ["suspend", "activate"],
        )

    def test_ordinary_writes_cannot_reactivate_a_suspended_account(self):
        user = account()
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=user.pk).update(is_active=False)
        set_account_status(actor=status_operator(), user_id=user.pk, action=StatusAction.SUSPEND)
        user.email = "renamed@example.org"
        with self.assertRaises(IntegrityError), transaction.atomic():
            user.save()
        user.save(update_fields=["email"])
        self.assertEqual(User.objects.get_by_natural_key("RENAMED@EXAMPLE.ORG").pk, user.pk)
        self.assertIsNone(active_account(user.pk))
        self.assertEqual(AccountStatusChange.objects.count(), 1)

    def test_password_and_existing_admin_session_deny_a_disabled_user(self):
        password = secrets.token_urlsafe(24)
        staff = account(password=password, is_staff=True)
        admin = User.objects.create_superuser("operator@example.org")
        self.assertTrue(self.client.login(username=staff.email, password=password))
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        set_account_status(actor=admin, user_id=staff.pk, action=StatusAction.SUSPEND)
        self.assertIsNone(authenticate(username=staff.email, password=password))
        self.assertIsNone(ModelBackend().get_user(staff.pk))
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("admin:login")))
        staff.refresh_from_db()
        self.assertTrue(staff.is_staff)
        self.assertFalse(staff.is_active)

    def test_status_rechecks_live_operator_and_protects_privileged_targets(self):
        user, plain_staff, operator = account(), account(is_staff=True), status_operator()
        perm = Permission.objects.get(codename="manage_account_status")
        user.user_permissions.add(perm)
        for actor, target in (
            (user, plain_staff),
            (plain_staff, user),
            (operator, operator),
            (operator, plain_staff),
        ):
            with (
                self.subTest(actor=actor.pk, target=target.pk),
                self.assertRaises(PermissionDenied),
            ):
                set_account_status(actor=actor, user_id=target.pk, action=StatusAction.SUSPEND)
        self.assertTrue(operator.has_perm("identity.manage_account_status"))
        operator.groups.clear()
        with self.assertRaises(PermissionDenied):
            set_account_status(actor=operator, user_id=user.pk, action=StatusAction.SUSPEND)
        self.assertFalse(AccountStatusChange.objects.exists())
        admin = User.objects.create_superuser("other@example.org")
        set_account_status(actor=admin, user_id=operator.pk, action=StatusAction.SUSPEND)
        operator.user_permissions.add(perm)
        with self.assertRaises(PermissionDenied):
            set_account_status(actor=operator, user_id=user.pk, action=StatusAction.SUSPEND)

    def test_admin_delegates_only_the_status_action_and_rolls_back_a_denied_selection(self):
        operator = status_operator()
        operator.user_permissions.add(Permission.objects.get(codename="view_user"))
        self.client.force_login(operator)
        regular = account()
        other_staff = account(is_staff=True)
        url = reverse("admin:identity_user_changelist")

        def submit(ids):
            return self.client.post(
                url, {"action": "suspend_accounts", "_selected_action": ids, "index": 0}
            )

        self.assertEqual(submit([regular.pk, other_staff.pk]).status_code, 403)
        self.assertTrue(User.objects.get(pk=regular.pk).is_active)
        self.assertFalse(AccountStatusChange.objects.exists())
        self.assertEqual(submit([regular.pk]).status_code, 302)
        self.assertEqual(AccountStatusChange.objects.get().actor_id, operator.pk)
        self.assertIsNone(active_account(regular.pk))
        response = self.client.post(
            reverse("admin:identity_user_change", args=[operator.pk]),
            {"is_superuser": "on", "is_active": "on", "email": operator.email},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.get(pk=operator.pk).is_superuser)

    def test_subject_lookup_is_exact_and_uses_live_account_state(self):
        user = account(id=UUID("ade63380-dac3-4b05-b961-6b62d16971de"))
        subject = str(user.pk)
        issuer = settings.AUTH_ISSUER
        with self.assertNumQueries(1):
            self.assertEqual(account_for_subject(issuer, subject), user)
        for other in (issuer + "/", "https://another.example.org"):
            with self.assertNumQueries(0):
                self.assertIsNone(account_for_subject(other, subject))
        for malformed in (subject.upper(), user.pk.hex, user.email, "not-a-uuid"):
            with self.assertNumQueries(0):
                self.assertIsNone(account_for_subject(issuer, malformed))
        self.assertIsNone(account_for_subject(issuer, str(uuid4())))
        set_account_status(actor=status_operator(), user_id=user.pk, action=StatusAction.SUSPEND)
        self.assertIsNone(account_for_subject(issuer, subject))

    def test_anonymous_and_unsaved_actors_have_no_account_authority(self):
        operator = status_operator()
        target = account()
        for actor in (AnonymousUser(), User(pk=operator.pk)):
            with self.assertRaises(PermissionDenied):
                set_account_status(actor=actor, user_id=target.pk, action=StatusAction.SUSPEND)
            with self.assertRaises(PermissionDenied):
                update_own_profile(actor=actor, display_name="Rejected", time_zone="UTC")
        self.assertFalse(AccountStatusChange.objects.exists() or Profile.objects.exists())

    def test_installed_allauth_subject_hooks(self):
        # Vendor apps register Django admin models and signals at startup. Isolate that registry.
        env = os.environ.copy()
        env.pop("GREENFIELD_DB_NAME_FILE", None)
        env.update(
            DJANGO_SETTINGS_MODULE="config.settings.test",
            GREENFIELD_DB_NAME=connection.settings_dict["NAME"],
        )
        result = subprocess.run(
            [sys.executable, "-m", "tests.oidc_subject_probe"],
            cwd=settings.BASE_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=25,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class ConcurrentStatusTests(TransactionTestCase):
    def test_competing_suspensions_commit_one_decision(self):
        user = account()
        operators = [status_operator(), status_operator()]
        barrier = Barrier(2)

        def suspend(operator):
            try:
                barrier.wait(timeout=8)
                return set_account_status(
                    actor=operator, user_id=user.pk, action=StatusAction.SUSPEND
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(suspend, operators))
        self.assertCountEqual(results, [True, False])
        self.assertEqual(AccountStatusChange.objects.count(), 1)
        self.assertIsNone(active_account(user.pk))


class BootstrapUpgradeTests(TransactionTestCase):
    def test_existing_bootstrap_rows_and_foreign_keys_survive_the_upgrade(self):
        migrate_args = {"verbosity": 0, "interactive": False}
        call_command("migrate", "identity", "0001_initial", **migrate_args)
        self.addCleanup(
            call_command, "migrate", "identity", "0002_account_foundation", **migrate_args
        )
        frozen = (
            MigrationExecutor(connection).loader.project_state([("identity", "0001_initial")]).apps
        )
        old_user = frozen.get_model("identity", "User")
        password = secrets.token_urlsafe(24)
        retained = old_user.objects.create(
            email="bootstrap@example.org", password=make_password(password), is_staff=True
        )
        disabled = old_user.objects.create(
            email="disabled@example.org", password=make_password(None), is_active=False
        )
        group = frozen.get_model("auth", "Group").objects.create(name="bootstrap-editors")
        retained.groups.add(group)
        log = LogEntry.objects.create(
            user_id=retained.pk, action_flag=1, object_repr="synthetic", change_message="[]"
        )
        call_command("migrate", "identity", "0002_account_foundation", **migrate_args)
        current = User.objects.get_by_natural_key("BOOTSTRAP@EXAMPLE.ORG")
        self.assertEqual(current.pk, retained.pk)
        self.assertTrue(current.check_password(password) and current.is_staff)
        self.assertEqual(current.groups.get().name, group.name)
        self.assertEqual(LogEntry.objects.get(pk=log.pk).user_id, current.pk)
        self.assertIsNone(active_account(disabled.pk))
        self.assertFalse(Profile.objects.exists() or AccountStatusChange.objects.exists())
