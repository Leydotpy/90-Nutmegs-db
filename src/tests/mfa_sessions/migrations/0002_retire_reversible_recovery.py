"""Retire incompatible recovery credentials and their central sessions in the DJ-06E profile."""

from django.db import migrations
from django.db.models import Q


def retire(apps, database, *, all_recovery):
    factors = (
        apps.get_model("mfa", "Authenticator").objects.using(database).filter(type="recovery_codes")
    )
    if not all_recovery:
        factors = factors.filter(
            ~Q(data__has_key="format")
            | ~Q(data__format="django-verifiers-v1")
            | ~Q(data__has_key="verifiers")
            | Q(data__has_key="seed")
            | Q(data__has_key="migrated_codes")
        )
    devices = (
        apps.get_model("usersessions", "UserSession")
        .objects.using(database)
        .filter(user_id__in=factors.values("user_id"))
    )
    apps.get_model("sessions", "Session").objects.using(database).filter(
        session_key__in=devices.values("session_key")
    ).delete()
    devices.delete()
    factors.delete()


def retire_legacy(apps, schema_editor):
    retire(apps, schema_editor.connection.alias, all_recovery=False)


def retire_on_rollback(apps, schema_editor):
    # Old software must never be handed a verifier set or a retired grant.
    retire(apps, schema_editor.connection.alias, all_recovery=True)


class Migration(migrations.Migration):
    dependencies = [
        ("mfa_sessions", "0001_initial"),
        ("mfa", "0003_authenticator_type_uniq"),
        ("sessions", "0001_initial"),
    ]
    operations = [migrations.RunPython(retire_legacy, retire_on_rollback)]
