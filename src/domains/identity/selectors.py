from uuid import UUID

from django.conf import settings

from .models import User


def active_account(user_id: UUID) -> User | None:
    return User.objects.filter(pk=user_id, is_active=True).first()


def account_for_subject(issuer: str, subject: str) -> User | None:
    """Resolve an already verified issuer/subject pair against current account state."""
    if issuer != settings.AUTH_ISSUER or not isinstance(subject, str) or len(subject) != 36:
        return None
    try:
        user_id = UUID(subject)
    except ValueError:
        return None
    # OIDC subjects are case-sensitive. Only the exact form emitted by allauth is valid.
    if user_id.version != 4 or str(user_id) != subject:
        return None
    return active_account(user_id)
