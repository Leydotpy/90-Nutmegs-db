"""Local account decisions after the upstream provider has authenticated a subject."""

from functools import partial

from allauth.account.adapter import get_adapter as get_account_adapter
from allauth.account.internal.flows.reauthentication import did_recently_reauthenticate
from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.internal.flows import connect
from allauth.socialaccount.models import SocialAccount, SocialApp
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render

from .account_state import account_lock, proof_is_current, verified_owner
from .models import User


def social_error(request, reason: str, status: int):
    if request.path_info.startswith("/_allauth/"):
        return JsonResponse({"status": status, "errors": [{"code": reason}]}, status=status)
    return render(request, "identity/social_error.html", {"reason": reason}, status=status)


def require_link_owner(request, user, stamp=None):
    if (
        not user.is_authenticated
        or verified_owner(user.email) != user
        or user.is_staff
        or user.is_superuser
        or not did_recently_reauthenticate(request)
        or (stamp is not None and not proof_is_current(stamp, user))
    ):
        raise ImmediateHttpResponse(social_error(request, "reauthenticate", 403))


def subject_lock(provider, subject):
    return account_lock(f"social:{provider}:", subject)


class SocialAdapter(DefaultSocialAccountAdapter):
    def list_apps(self, request, provider=None, client_id=None):
        return [
            SocialApp(provider=name, name=name.title(), **registration)
            for name, registration in settings.SOCIAL_REGISTRATIONS.items()
            if (provider is None or provider == name)
            and (client_id is None or client_id == registration["client_id"])
        ]

    def can_authenticate_by_email(self, login, email):
        return False

    def get_requests_session(self):
        session = super().get_requests_session()

        def provider_status(response, *args, **kwargs):
            if response.status_code >= 500:
                response.raise_for_status()

        session.hooks["response"].append(provider_status)
        session.request = partial(session.request, allow_redirects=False)
        return session

    def on_authentication_error(
        self, request, provider, error="unknown", exception=None, extra_context=None
    ):
        from requests import RequestException

        if error == "cancelled":
            raise ImmediateHttpResponse(social_error(request, "cancelled", 400))
        if isinstance(exception, RequestException):
            raise ImmediateHttpResponse(social_error(request, "unavailable", 503))
        raise ImmediateHttpResponse(social_error(request, "restart", 400))

    def pre_social_login(self, request, sociallogin):
        state = getattr(request, "social_state", None)
        if not state or not getattr(request, "social_claims_verified", False):
            raise ImmediateHttpResponse(social_error(request, "restart", 400))
        # The token exchange is finished. These credentials have no local owner.
        sociallogin.token = None
        if state["process"] == "connect":
            with transaction.atomic():
                owner = User.objects.select_for_update().get(pk=request.user.pk)
                require_link_owner(request, owner, state["data"]["owner"])
                if sociallogin.is_existing:
                    if sociallogin.account.user_id != owner.pk:
                        raise ImmediateHttpResponse(social_error(request, "conflict", 409))
                else:
                    sociallogin.connect(request, owner)
            request.session.cycle_key()
            raise ImmediateHttpResponse(redirect("socialaccount_connections"))
        if request.user.is_authenticated:
            raise ImmediateHttpResponse(social_error(request, "restart", 409))
        if sociallogin.is_existing:
            user = sociallogin.user
            if user.is_staff or user.is_superuser or verified_owner(user.email) != user:
                raise ImmediateHttpResponse(social_error(request, "recover", 409))
            return
        addresses = sociallogin.email_addresses
        if not addresses or not addresses[0].verified:
            raise ImmediateHttpResponse(social_error(request, "recover", 409))
        email = addresses[0].email
        request.account_locks.enter_context(account_lock("email:", email))
        if (
            User.objects.filter(email=email).exists()
            or EmailAddress.objects.filter(email=email).exists()
        ):
            raise ImmediateHttpResponse(social_error(request, "recover", 409))

    @transaction.atomic
    def save_user(self, request, sociallogin, form=None):
        addresses = sociallogin.email_addresses
        if form is not None or len(addresses) != 1 or not addresses[0].verified:
            raise ImmediateHttpResponse(social_error(request, "recover", 409))
        claimed = addresses[0].email
        user = super().save_user(request, sociallogin)
        if (
            user.email != claimed
            or EmailAddress.objects.filter(user=user).exclude(email=claimed).exists()
        ):
            raise ImmediateHttpResponse(social_error(request, "recover", 409))
        # Allauth's form email validator may omit an international local part.
        # The issuer-signed address has already passed our canonical mailbox validator.
        primary, _ = EmailAddress.objects.get_or_create(
            user=user, email=claimed, defaults={"primary": True, "verified": True}
        )
        if not (primary.primary and primary.verified):
            primary.primary = primary.verified = True
            primary.save(update_fields=["primary", "verified"])
        from .lifecycle import first_verified

        first_verified(user)
        return user

    def validate_disconnect(self, account, accounts):
        remaining = accounts.exclude(pk=account.pk).filter(
            provider__in=settings.SOCIAL_REGISTRATIONS
        )
        if not remaining.exists() and not (
            account.user.has_usable_password()
            and verified_owner(account.user.email) == account.user
        ):
            raise self.validation_error("disconnect_last")


def unlink(request, account_id):
    if (
        not isinstance(account_id, str)
        or not account_id.isascii()
        or not account_id.isdigit()
        or len(account_id) > 10
    ):
        return social_error(request, "conflict", 404)
    binding = SocialAccount.objects.filter(pk=account_id, user=request.user).first()
    if binding is None:
        return social_error(request, "conflict", 404)
    with subject_lock(binding.provider, binding.uid), transaction.atomic():
        owner = User.objects.select_for_update().get(pk=request.user.pk)
        require_link_owner(request, owner)
        current = SocialAccount.objects.filter(pk=binding.pk, user=owner).first()
        if current is None:
            return social_error(request, "conflict", 404)
        current.user = owner
        try:
            connect.validate_disconnect(request, current)
        except ValidationError:
            return social_error(request, "last", 409)
        if current.provider in settings.SOCIAL_REGISTRATIONS:
            connect.disconnect(request, current)
        else:
            # The vendor notification resolves its provider from an active registration.
            current.delete()
            get_account_adapter().send_notification_mail(
                "socialaccount/email/account_disconnected",
                owner,
                {"provider": current.provider.title()},
            )
    request.session.cycle_key()
    return redirect("socialaccount_connections")
