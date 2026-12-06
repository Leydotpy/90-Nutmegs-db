"""Transactional revocation for the installed issuer qualification profiles."""

from django.apps import apps
from oauth2_provider.models import (
    get_access_token_model,
    get_grant_model,
    get_id_token_model,
    get_refresh_token_model,
)

from .models import GrantWindow


def revoke_grants(user, *, erasure):
    GrantWindow.objects.filter(user=user).delete()
    for model in (
        get_grant_model(),
        get_refresh_token_model(),
        get_access_token_model(),
        get_id_token_model(),
    ):
        model.objects.filter(user=user).delete()
    if erasure and apps.is_installed("tests.bff"):
        apps.get_model("bff", "GuestReference").objects.filter(owner=user).delete()
