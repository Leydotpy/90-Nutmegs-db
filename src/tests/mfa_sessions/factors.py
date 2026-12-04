"""Apply the product's recovery-path and exact-origin rules around allauth."""

import json
from functools import wraps

from allauth.headless.mfa.views import ManageTOTPView, ManageWebAuthnView
from allauth.mfa.models import Authenticator
from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from fido2.utils import websafe_decode
from fido2.webauthn import CollectedClientData

from domains.identity.account_state import verified_owner
from domains.identity.models import User


def can_remove(owner, ids):
    if verified_owner(owner.email) != owner:
        return False
    if (
        owner.has_usable_password()
        or owner.socialaccount_set.filter(provider__in=settings.SOCIAL_REGISTRATIONS).exists()
    ):
        return True
    remaining = Authenticator.objects.filter(user=owner, type=Authenticator.Type.WEBAUTHN).exclude(
        pk__in=ids
    )
    return any(key.wrap().is_passwordless for key in remaining)


def need_recovery_path():
    return JsonResponse({"status": 409, "errors": [{"code": "last_recovery_path"}]}, status=409)


def guard_html_removal(view, factor_type):
    @wraps(view)
    @transaction.atomic
    def guarded(request, *args, **kwargs):
        if request.method == "POST" and request.user.is_authenticated:
            owner = User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
            factors = Authenticator.objects.filter(user=owner, type=factor_type)
            if "pk" in kwargs:
                factors = factors.filter(pk=kwargs["pk"])
            if factors.exists() and not can_remove(owner, factors.values("pk")):
                return need_recovery_path()
        return view(request, *args, **kwargs)

    return guarded


class TotpView(ManageTOTPView):
    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        owner = User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        factors = Authenticator.objects.filter(user=owner, type=Authenticator.Type.TOTP)
        if factors.exists() and not can_remove(owner, factors.values("pk")):
            return need_recovery_path()
        return super().delete(request, *args, **kwargs)


class KeyView(ManageWebAuthnView):
    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        owner = User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        if not can_remove(owner, self.input.cleaned_data["authenticators"].values("pk")):
            return need_recovery_path()
        return super().delete(request, *args, **kwargs)


def credential_origin_matches(request):
    """Allauth/FIDO2 verifies the complete signed ceremony after this product origin check."""
    try:
        fields = (
            json.loads(request.body) if request.content_type == "application/json" else request.POST
        )
        credential = fields.get("credential")
        if credential is None:
            return True  # Ordinary management forms have no assertion to inspect.
        if isinstance(credential, str):
            credential = json.loads(credential)
        data = CollectedClientData(websafe_decode(credential["response"]["clientDataJSON"]))
        return data.origin == settings.AUTH_ISSUER and not data.cross_origin
    except TypeError, ValueError, KeyError, AttributeError, UnicodeError:
        return False
