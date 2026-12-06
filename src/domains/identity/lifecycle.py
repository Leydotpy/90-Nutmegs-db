"""Account transitions and their durable invalidation event share the user's row lock."""

from datetime import timedelta
from uuid import UUID, uuid4

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.apps import apps
from django.conf import settings
from django.contrib.auth import HASH_SESSION_KEY
from django.contrib.auth.hashers import make_password
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from config.telemetry import correlation_id
from domains.events.outbox import enqueue
from integrations.event_routes import EventRoute
from nutmegs.contracts.v1 import services_pb2 as wire

from .account_state import recently_proved, verified_owner
from .models import (
    AccountStatusChange,
    ErasureRecipient,
    ErasureRequest,
    IdentityHold,
    LifecycleChange,
    LifecycleState,
    PendingSignup,
    Profile,
    StatusAction,
    User,
)
from .staff import retire_for_lifecycle

ROUTE = EventRoute("django.identity", "identity.lifecycle", None)


class LifecycleConflict(Exception):
    """A completed or superseded decision cannot be changed by retrying it."""


def _record(
    user: User,
    state: LifecycleState,
    actor: UUID | None,
    trace: UUID,
    *,
    event_id: UUID | None = None,
) -> None:
    """Caller holds the user lock. A transport failure cannot separate state and evidence."""
    now = timezone.now()
    user.lifecycle_version += 1
    change = LifecycleChange.objects.create(
        event_id=event_id or uuid4(),
        subject_id=user.pk,
        actor_id=actor,
        state=state,
        version=user.lifecycle_version,
        correlation_id=trace,
        occurred_at=now,
    )
    active = state == LifecycleState.ACTIVE
    if user.is_active != active:
        AccountStatusChange.objects.create(
            actor_id=actor or user.pk,
            subject_id=user.pk,
            correlation_id=trace,
            action=StatusAction.ACTIVATE if active else StatusAction.SUSPEND,
        )
    user.is_active = active
    if state in (LifecycleState.SUSPENDED, LifecycleState.DELETION_PENDING):
        user.session_generation = uuid4()
        revoke_access(user, trace, erasure=state == LifecycleState.DELETION_PENDING)
    User.objects.filter(pk=user.pk).update(
        is_active=active,
        lifecycle_version=user.lifecycle_version,
        session_generation=user.session_generation,
    )
    event = wire.Event(
        event_id=str(change.pk),
        type="identity.lifecycle.changed",
        schema_version=1,
        producer=ROUTE.producer,
        correlation_id=str(trace),
        aggregate_type="user",
        aggregate_id=str(user.pk),
        aggregate_version=user.lifecycle_version,
    )
    event.occurred_at.FromDatetime(now)
    event.identity_lifecycle.state = {
        LifecycleState.ACTIVE: wire.ACTIVE,
        LifecycleState.SUSPENDED: wire.SUSPENDED,
        LifecycleState.DELETION_PENDING: wire.DELETION_PENDING,
        LifecycleState.DELETED: wire.DELETED,
    }[state]
    enqueue(event, ROUTE)


def trace_id() -> UUID:
    value = correlation_id.get()
    return UUID(value) if value else uuid4()


def first_verified(user: User) -> None:
    # At the public confirmation, social-signup and login entry points the transaction already owns this user.
    if user.is_active and user.lifecycle_version == 0:
        _record(user, LifecycleState.ACTIVE, user.pk, trace_id())


def change_operator_status(user: User, active: bool, actor: UUID, trace: UUID) -> bool:
    if ErasureRequest.objects.filter(user=user).exists():
        if active:
            raise LifecycleConflict
        return False
    if user.is_active == active:
        return False
    _record(user, LifecycleState.ACTIVE if active else LifecycleState.SUSPENDED, actor, trace)
    return True


def lock_erasure(subject: UUID) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", ["erasure:" + str(subject)]
        )


def revoke_access(user: User, trace: UUID, *, erasure: bool) -> None:
    # The issuer adapter uses the same database transaction. No remote request occurs here.
    adapter = getattr(settings, "IDENTITY_REVOKE_ISSUER_GRANTS", None)
    if adapter:
        import_string(adapter)(user, erasure=erasure)
    if apps.is_installed("allauth.usersessions"):
        from allauth.usersessions.adapter import get_adapter

        devices = apps.get_model("usersessions", "UserSession").objects.filter(user=user)
        get_adapter().end_sessions(devices)
    Session.objects.filter(sessionowner__subject_id=user.pk).delete()
    retire_for_lifecycle(user, trace)


@transaction.atomic
def request_erasure(request) -> ErasureRequest:
    from django.utils.crypto import constant_time_compare

    user = User.objects.select_for_update().get(pk=request.user.pk)
    if (
        not recently_proved(request, require_enrolled=True)
        or not user.is_active
        or user.is_staff
        or user.is_superuser
        or not constant_time_compare(
            user.get_session_auth_hash(), request.session.get(HASH_SESSION_KEY, "")
        )
        or verified_owner(user.email) != user
    ):
        raise PermissionDenied
    lock_erasure(user.pk)
    now = timezone.now()
    case = ErasureRequest.objects.create(
        user=user, requested_at=now, due_at=now + timedelta(days=30)
    )
    ErasureRecipient.objects.bulk_create(
        [
            ErasureRecipient(request=case, owner=owner)
            for owner in settings.IDENTITY_ERASURE_RECIPIENTS
        ]
    )
    _record(user, LifecycleState.DELETION_PENDING, user.pk, trace_id(), event_id=case.pk)
    # Credentials cannot be retained under a contact or profile hold.
    User.objects.filter(pk=user.pk).update(password=make_password(None), last_login=None)
    user.groups.clear()
    user.user_permissions.clear()
    SocialAccount.objects.filter(user=user).delete()
    from django.contrib.admin.models import LogEntry
    from django.contrib.contenttypes.models import ContentType
    from django.db.models import Q

    LogEntry.objects.filter(
        Q(user_id=user.pk)
        | Q(content_type=ContentType.objects.get_for_model(User), object_id=str(user.pk))
    ).update(object_repr="[redacted]", change_message="")
    if apps.is_installed("allauth.mfa"):
        apps.get_model("mfa", "Authenticator").objects.filter(user=user).delete()
    PendingSignup.objects.filter(user=user).delete()
    return case


@transaction.atomic
def reconcile(case_id: UUID) -> bool:
    uid = ErasureRequest.objects.values_list("user_id", flat=True).get(pk=case_id)
    user = User.objects.select_for_update().get(pk=uid)
    lock_erasure(uid)
    case = ErasureRequest.objects.get(pk=case_id)
    if case.completed_at:
        return True
    if not case.identity_erased_at:
        held = set(
            IdentityHold.objects.filter(subject_id=uid, released_at__isnull=True).values_list(
                "scope", flat=True
            )
        )
        if IdentityHold.Scope.PROFILE not in held:
            Profile.objects.filter(user=user).delete()
        if IdentityHold.Scope.CONTACT not in held:
            EmailAddress.objects.filter(user=user).delete()
            if not user.email.endswith("@erased.invalid"):
                User.objects.filter(pk=uid).update(email=f"{uuid4().hex}@erased.invalid")
        if not held:
            case.identity_erased_at = timezone.now()
            case.save(update_fields=["identity_erased_at"])
    if (
        case.identity_erased_at
        and not case.recipients.filter(acknowledged_at__isnull=True).exists()
    ):
        case.completed_at = timezone.now()
        case.save(update_fields=["completed_at"])
        _record(user, LifecycleState.DELETED, None, trace_id())
    return case.completed_at is not None


@transaction.atomic
def acknowledge(case_id: UUID, owner: str, evidence: UUID) -> None:
    # Authority comes from the authenticated database session, never a submitted owner claim.
    require_db_role("nutmegs_erasure_" + owner.replace("-", "_"))
    receipt = (
        ErasureRecipient.objects.select_for_update().filter(request_id=case_id, owner=owner).first()
    )
    if receipt is None:
        raise PermissionDenied
    if receipt.acknowledged_at:
        if receipt.evidence_id != evidence:
            raise LifecycleConflict
        return
    receipt.acknowledged_at, receipt.evidence_id = timezone.now(), evidence
    receipt.save(update_fields=["acknowledged_at", "evidence_id"])


def require_db_role(expected: str) -> None:

    with connection.cursor() as cursor:
        cursor.execute("SELECT current_user")
        if cursor.fetchone()[0] != expected:
            raise PermissionDenied


@transaction.atomic
def set_hold(
    subject: UUID, scope: IdentityHold.Scope, ticket: UUID, review_at=None, *, release=False
) -> None:
    require_db_role("nutmegs_privacy_hold")
    lock_erasure(subject)
    user = User.objects.get(pk=subject)
    existing = IdentityHold.objects.filter(pk=ticket).first()
    now = timezone.now()
    if existing:
        if (existing.subject_id, existing.scope) != (subject, scope):
            raise LifecycleConflict
        if release:
            if not existing.released_at:
                existing.released_at = now
                existing.save(update_fields=["released_at"])
        elif existing.released_at or review_at != existing.review_at:
            raise LifecycleConflict
        return
    if (
        release
        or review_at is None
        or review_at <= now
        or ErasureRequest.objects.filter(user=user, identity_erased_at__isnull=False).exists()
    ):
        raise LifecycleConflict
    if ErasureRequest.objects.filter(user=user).exists() and (
        (scope == IdentityHold.Scope.CONTACT and user.email.endswith("@erased.invalid"))
        or (scope == IdentityHold.Scope.PROFILE and not Profile.objects.filter(user=user).exists())
    ):
        raise LifecycleConflict
    IdentityHold.objects.create(
        ticket=ticket, subject_id=subject, scope=scope, placed_at=now, review_at=review_at
    )
