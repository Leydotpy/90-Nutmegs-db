import logging
from uuid import UUID, uuid4

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import transaction

from .models import AccountStatusChange, Profile, StatusAction, User

log = logging.getLogger(__name__)


@transaction.atomic
def set_account_status(
    *,
    actor: User | AnonymousUser,
    user_id: UUID,
    action: StatusAction,
    correlation_id: UUID | None = None,
) -> bool:
    """Return whether an authorized operator changed the authoritative Django flag."""
    action = StatusAction(action)
    if not isinstance(actor, User) or actor._state.adding:
        raise PermissionDenied
    # Fetch fresh permissions and lock both accounts in the same order across requests.
    accounts = {
        user.pk: user
        for user in User.objects.select_for_update()
        .filter(pk__in=(actor.pk, user_id))
        .order_by("pk")
    }
    operator = accounts.get(actor.pk)
    target = accounts.get(user_id)
    if (
        operator is None
        or not operator.is_active
        or not operator.is_staff
        or not operator.has_perm("identity.manage_account_status")
        or operator.pk == user_id
        or (target and (target.is_staff or target.is_superuser) and not operator.is_superuser)
    ):
        log.warning("Account status change denied", extra={"event": "account_status_denied"})
        raise PermissionDenied
    if target is None:
        raise User.DoesNotExist
    active = action == StatusAction.ACTIVATE
    if target.is_active == active:
        return False
    AccountStatusChange.objects.create(
        actor_id=operator.pk,
        subject_id=user_id,
        action=action,
        correlation_id=correlation_id or uuid4(),
    )
    User.objects.filter(pk=user_id).update(is_active=active)
    return True


@transaction.atomic
def update_own_profile(
    *, actor: User | AnonymousUser, display_name: str, time_zone: str
) -> Profile:
    if (
        not isinstance(actor, User)
        or actor._state.adding
        or not User.objects.select_for_update().filter(pk=actor.pk, is_active=True).exists()
    ):
        raise PermissionDenied
    profile, _ = Profile.objects.get_or_create(user_id=actor.pk)
    profile.display_name = display_name
    profile.time_zone = time_zone
    profile.full_clean()
    profile.save(update_fields=["display_name", "time_zone"])
    return profile
