from uuid import uuid4

from django.contrib.auth.models import Group, Permission

from domains.identity.models import User


def account(email: str | None = None, *, password: str | None = None, **fields) -> User:
    return User.objects.create_user(email or f"user-{uuid4().hex}@example.org", password, **fields)


def status_operator() -> User:
    user = account(is_staff=True)
    group, _ = Group.objects.get_or_create(name="fixture-status-operators")
    group.permissions.add(
        Permission.objects.get(content_type__app_label="identity", codename="manage_account_status")
    )
    user.groups.add(group)
    return user
