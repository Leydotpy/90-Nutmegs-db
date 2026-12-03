import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier

from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from domains.identity.models import User


class IdentityTests(TestCase):
    def test_target_tables_and_swappable_identity_fks(self):
        tables = set(connection.introspection.table_names())
        self.assertEqual(connection.vendor, "postgresql")
        self.assertEqual(get_user_model(), User)
        self.assertTrue(admin.site.is_registered(User))
        self.assertEqual(
            tables,
            {
                "account_emailaddress",
                "account_emailconfirmation",
                "auth_group",
                "auth_group_permissions",
                "auth_permission",
                "django_admin_log",
                "django_content_type",
                "django_migrations",
                "django_session",
                "events_eventrecord",
                "events_operatoraudit",
                "events_quarantinedmessage",
                "events_streamposition",
                "identity_accountstatuschange",
                "identity_pendingsignup",
                "identity_profile",
                "identity_user",
                "identity_user_groups",
                "identity_user_user_permissions",
                "socialaccount_socialaccount",
                "socialaccount_socialapp",
                "socialaccount_socialtoken",
            },
        )
        self.assertEqual(LogEntry._meta.get_field("user").remote_field.model, User)
        for table in (
            "django_admin_log",
            "socialaccount_socialaccount",
            "account_emailaddress",
            "identity_pendingsignup",
            "identity_profile",
            "identity_user_groups",
            "identity_user_user_permissions",
        ):
            with connection.cursor() as cursor:
                constraints = connection.introspection.get_constraints(cursor, table)
            self.assertIn(
                ("identity_user", "id"), {item["foreign_key"] for item in constraints.values()}
            )

    def test_login_canonicalization_and_uuid(self):
        password = secrets.token_urlsafe(24)
        user = User.objects.create_user("  CAFE\u0301.Extra+One@Bücher.de  ", password)
        self.assertEqual(user.email, "café.extra+one@xn--bcher-kva.de")
        self.assertEqual(user.pk.version, 4)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password(password))
        self.assertEqual(authenticate(username="CAFÉ.EXTRA+ONE@BÜCHER.DE", password=password), user)
        self.assertIsNone(authenticate(username="invalid", password=password))
        self.assertIsNone(authenticate(username=user.email, password=secrets.token_urlsafe(24)))
        self.assertNotEqual(User.objects.create_user("caféextra+one@bücher.de").pk, user.pk)
        self.assertNotEqual(User.objects.create_user("café.extra@bücher.de").pk, user.pk)

    async def test_async_lookup_uses_the_same_canonical_key(self):
        from asgiref.sync import sync_to_async

        user = await sync_to_async(User.objects.create_user)("café@example.org")
        self.assertEqual(await User.objects.aget_by_natural_key(" CAFE\u0301@EXAMPLE.ORG "), user)

    def test_admin_forms_and_management_command(self):
        password = secrets.token_urlsafe(24)
        operator = User.objects.create_superuser("ａdmin@example.org", password)
        login = self.client.post(
            reverse("admin:login"),
            {
                "username": "ＡDMIN@example.org",
                "password": password,
                "next": reverse("admin:index"),
            },
        )
        self.assertRedirects(login, reverse("admin:index"))
        response = self.client.post(
            reverse("admin:identity_user_add"),
            {
                "email": "LOCAL+Edit@Example.org",
                "usable_password": "true",  # pragma: allowlist secret (form checkbox)
                "password1": password,
                "password2": password,
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email="local+edit@example.org")
        self.assertTrue(user.check_password(password))
        response = self.client.post(
            reverse("admin:identity_user_change", args=[user.pk]),
            {
                "email": "ReName@Example.org",
                "is_active": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.get(pk=user.pk).email, "rename@example.org")
        self.assertEqual(LogEntry.objects.filter(user=operator).count(), 2)
        call_command(
            "createsuperuser", email="Editor@Example.org", interactive=False, stdout=StringIO()
        )
        editor = User.objects.get(email="editor@example.org")
        self.assertTrue(editor.is_staff and editor.is_superuser)
        for flags in ({"is_staff": False}, {"is_superuser": False}):
            with self.assertRaises(ValueError):
                User.objects.create_superuser("other@example.org", **flags)

    def test_invalid_and_reserved_addresses_do_not_create_users(self):
        for address in ("", "a@@b.com", "a\ncc@example.com"):
            with self.subTest(address=address), self.assertRaises(ValidationError):
                User.objects.create_user(address)
        self.assertFalse(User.objects.exists())

    def test_bulk_writes_cannot_bypass_email_constraints(self):
        user = User.objects.create_user("café@example.org")
        self.assertFalse(user.has_usable_password())
        for address in (
            "café@example.org",
            "CAFÉ@example.org",
            "cafe\u0301@example.org",
            "a@bücher.de",
            " a@example.org ",
            "",
            "a@@example.org",
            "a@-invalid.org",
        ):
            with (
                self.subTest(address=address),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                User.objects.bulk_create([User(email=address)])

    def test_user_id_is_immutable_in_orm_and_database(self):
        user = User.objects.create_user("immutable@example.org")
        original = user.pk
        user.pk = uuid.uuid4()
        with self.assertRaises(ValidationError):
            user.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=original).update(id=uuid.uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([User(id=uuid.uuid1(), email="other@example.org")])
        self.assertEqual(list(User.objects.values_list("pk", flat=True)), [original])


class ConcurrentIdentityTests(TransactionTestCase):
    def test_two_connections_can_reserve_a_canonical_address_only_once(self):
        barrier = Barrier(2)

        def insert(email):
            try:
                barrier.wait(timeout=10)
                with transaction.atomic():
                    User.objects.create_user(email)
                return "created"
            except IntegrityError:
                return "duplicate"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(insert, ("CAFÉ@BÜCHER.DE", "cafe\u0301@xn--bcher-kva.de")))
        self.assertCountEqual(outcomes, ["created", "duplicate"])
        self.assertEqual(User.objects.count(), 1)
