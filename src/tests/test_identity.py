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

from domains.identity.models import User


class IdentityTests(TestCase):
    def test_target_tables_and_swappable_identity_fks(self):
        tables = set(connection.introspection.table_names())
        self.assertEqual(connection.vendor, "postgresql")
        self.assertEqual(get_user_model(), User)
        self.assertFalse(admin.site.is_registered(User))
        self.assertEqual(
            tables,
            {
                "account_emailaddress",
                "account_emailconfirmation",
                "auth_group",
                "auth_group_permissions",
                "auth_permission",
                "content_editorialtopic",
                "content_episode",
                "content_publicationaudit",
                "content_publicationintent",
                "content_publicationrevision",
                "content_season",
                "content_show",
                "django_admin_log",
                "django_content_type",
                "django_migrations",
                "django_session",
                "events_eventrecord",
                "events_operatoraudit",
                "events_quarantinedmessage",
                "events_streamposition",
                "football_alias",
                "football_competition",
                "football_competitionseason",
                "football_contentfootballlink",
                "football_country",
                "football_editorialcorrection",
                "football_entity",
                "football_fixture",
                "football_matchevent",
                "football_observation",
                "football_person",
                "football_projectionrepair",
                "football_region",
                "football_squadmembership",
                "football_team",
                "media_assetversion",
                "media_mediaasset",
                "media_mediaaudit",
                "media_mediavariant",
                "media_notification",
                "media_registration",
                "media_removal",
                "media_storagelocation",
                "media_uploadintent",
                "creators_creatorprofile",
                "creators_organization",
                "creators_membership",
                "creators_invitation",
                "creators_stewardship",
                "creators_transfer",
                "creators_network",
                "creators_networkshow",
                "creators_review",
                "creators_creatoraudit",
                "commerce_plan",
                "commerce_planbenefit",
                "commerce_price",
                "commerce_episodeplanrule",
                "commerce_subscription",
                "commerce_entitlementgrant",
                "commerce_commerceaudit",
                "billing_checkoutintent",
                "billing_providerbillingevent",
                "billing_ledgerentry",
                "billing_reconciliation",
                "playback_listenerhistory",
                "playback_playbackdevice",
                "playback_playbackprogress",
                "playback_listeningsession",
                "playback_playbackpreference",
                "library_queue",
                "library_receipt",
                "library_queueitem",
                "library_folder",
                "library_playlist",
                "library_playlistitem",
                "library_follow",
                "library_bookmark",
                "library_inboxitem",
                "library_downloadpolicy",
                "library_downloadintent",
                "transcripts_edition",
                "transcripts_textrequest",
                "transcripts_revision",
                "transcripts_segment",
                "transcripts_chapter",
                "processing_workflow",
                "processing_processingattempt",
                "processing_processingjob",
                "processing_processingjob_requires",
                "identity_accountstatuschange",
                "identity_pendingsignup",
                "identity_sessionowner",
                "identity_lifecyclechange",
                "identity_erasurerequest",
                "identity_erasurerecipient",
                "identity_identityhold",
                "identity_staffaccessrequest",
                "identity_staffappointment",
                "identity_staffaudit",
                "identity_staffbootstrap",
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

    def test_bootstrap_superuser_cannot_open_a_password_only_admin_site(self):
        password = secrets.token_urlsafe(24)
        operator = User.objects.create_superuser("ａdmin@example.org", password)
        self.assertTrue(self.client.login(username="ＡDMIN@example.org", password=password))
        self.assertEqual(self.client.get("/admin/").status_code, 404)
        self.assertEqual(
            self.client.post("/admin/identity/user/add/", {"email": "new@example.org"}).status_code,
            404,
        )
        self.assertFalse(User.objects.filter(email="new@example.org").exists())
        self.assertEqual(LogEntry.objects.filter(user=operator).count(), 0)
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
