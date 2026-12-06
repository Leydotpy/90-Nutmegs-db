from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from allauth.account.authentication import get_authentication_records
from allauth.account.models import EmailAddress
from django.db import connection, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from .models import AccountStatusChange, PendingSignup, Profile, User

RESERVATION_AGE = timedelta(days=7)


def primary_sign_in_at(request) -> datetime | None:
    """Earliest primary proof tied to this authenticated allauth session."""
    stamps = []
    for record in get_authentication_records(request, request.user):
        passkey = (record.get("method"), record.get("type"), record.get("passwordless")) == (
            "mfa",
            "webauthn",
            True,
        )
        if (
            passkey or record.get("method") in {"password", "code", "socialaccount"}
        ) and not record.get("reauthenticated"):
            stamp = record.get("at")
            if isinstance(stamp, (int, float)):
                stamps.append(stamp)
    return datetime.fromtimestamp(min(stamps), UTC) if stamps else None


@contextmanager
def account_lock(namespace: str, value: str) -> Iterator[None]:
    """Serialize requests without opening a transaction around mail or Valkey I/O."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", [namespace + value])
        try:
            yield
        finally:
            cursor.execute(
                "SELECT pg_advisory_unlock(hashtextextended(%s, 0))", [namespace + value]
            )


def lock_addresses(old: str, new: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT identity_lock_addresses(%s, %s)", [old, new])


def verified_owner(email: str) -> User | None:
    return User.objects.filter(
        email=email,
        is_active=True,
        emailaddress__email=email,
        emailaddress__verified=True,
        emailaddress__primary=True,
    ).first()


def remember_proof(request, purpose: str, user: User | None) -> None:
    key = f"identity_proof_{purpose}"
    if user is None:
        request.session.pop(key, None)
    else:
        request.session[key] = [str(user.pk), user.email, user.get_session_auth_hash()]


def proof_is_current(stamp: list[str], user: User) -> bool:
    subject, email, digest = stamp
    return (
        user.is_active
        and str(user.pk) == subject
        and user.email == email
        and constant_time_compare(user.get_session_auth_hash(), digest)
    )


@transaction.atomic
def expire_reservation(user_id) -> bool:
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if (
        not user
        or not PendingSignup.objects.filter(
            user=user, created_at__lte=timezone.now() - RESERVATION_AGE
        ).exists()
    ):
        return False
    if (
        not user.is_active
        or user.last_login
        or user.is_staff
        or user.is_superuser
        or AccountStatusChange.objects.filter(subject_id=user.pk).exists()
        or Profile.objects.filter(user=user).exists()
        or user.groups.exists()
        or user.user_permissions.exists()
        or EmailAddress.objects.filter(user=user, verified=True).exists()
    ):
        return False
    user.delete()
    return True


def recently_proved(request, *, require_enrolled=False):
    from django.apps import apps

    now = timezone.now().timestamp()
    for record in get_authentication_records(request, request.user):
        if not record.get("reauthenticated") or not 0 <= now - record["at"] < 300:
            continue
        if record.get("method") == "password":
            return True
        if record.get("method") == "mfa" and record.get("type") in {"totp", "webauthn"}:
            if not require_enrolled or (
                apps.is_installed("allauth.mfa")
                and apps.get_model("mfa", "Authenticator")
                .objects.filter(user=request.user, pk=record.get("id"), type=record["type"])
                .exists()
            ):
                return True
    return False
