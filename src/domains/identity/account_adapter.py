from urllib.parse import urlsplit

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.internal.flows.reauthentication import did_recently_reauthenticate
from allauth.account.models import EmailAddress
from allauth.core import context as account_context
from allauth.core.exceptions import ImmediateHttpResponse
from django.contrib.sites.shortcuts import get_current_site
from django.db import transaction
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .account_state import RESERVATION_AGE, lock_addresses, remember_proof, verified_owner
from .browser import current_proof, deliver_account_mail, restart_response, same_origin
from .emails import canonical_email
from .lifecycle import first_verified
from .models import PendingSignup, User


class AccountAdapter(DefaultAccountAdapter):
    def clean_email(self, email):
        return canonical_email(email)

    def authenticate(self, request, **credentials):
        user = super().authenticate(request, **credentials)
        return user if user and user.is_active else None

    def get_client_ip(self, request):
        return request.META.get("REMOTE_ADDR", "")

    def is_safe_url(self, url):
        if not url or "\\" in url or url.startswith("//"):
            return False
        try:
            parsed = urlsplit(url)
            if parsed.netloc or parsed.scheme:
                return same_origin(url) and url_has_allowed_host_and_scheme(url, {parsed.netloc})
            return url.startswith("/") and url_has_allowed_host_and_scheme(url, set())
        except ValueError:
            return False

    @transaction.atomic
    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=commit)
        if commit:
            PendingSignup.objects.create(user=user)
        return user

    def send_confirmation_mail(self, request, emailconfirmation, signup):
        remember_proof(request, "verify", emailconfirmation.email_address.user)
        super().send_confirmation_mail(request, emailconfirmation, signup)

    def send_mail(self, template_prefix, email, context):
        request = account_context.request
        if template_prefix in ("account/email/login_code", "account/email/password_reset_code"):
            owner = verified_owner(email)
            if not owner:
                return
            purpose = "reset" if template_prefix.endswith("password_reset_code") else "login"
            if not context.get("reauthentication") and (owner.is_staff or owner.is_superuser):
                return
            if context.get("reauthentication"):
                purpose = "reauthenticate"
            remember_proof(request, purpose, owner)
        template_context = {
            "request": request,
            "email": email,
            "current_site": get_current_site(request),
            **context,
        }
        message = self.render_mail(template_prefix, email, template_context)
        delivery = getattr(request, "account_mail", None)
        if delivery is None:
            transaction.on_commit(lambda: deliver_account_mail(message))
        else:
            transaction.on_commit(lambda: delivery.append(message))

    @transaction.atomic
    def confirm_email(self, request, email_address):
        old_email = email_address.user.email
        email = canonical_email(email_address.email)
        lock_addresses(old_email, email)
        user = User.objects.select_for_update().filter(pk=email_address.user_id).first()
        if user is None or user.email != old_email or not current_proof(request, user):
            raise ImmediateHttpResponse(restart_response(request))
        if (
            not user.is_active
            or PendingSignup.objects.filter(
                user=user, created_at__lte=timezone.now() - RESERVATION_AGE
            ).exists()
        ):
            raise ImmediateHttpResponse(restart_response(request))
        if user.email != email and (
            request.user.pk != user.pk or not did_recently_reauthenticate(request)
        ):
            raise ImmediateHttpResponse(restart_response(request))
        if (
            User.objects.filter(email=email).exclude(pk=user.pk).exists()
            or EmailAddress.objects.filter(email=email).exclude(user=user).exists()
        ):
            raise ImmediateHttpResponse(restart_response(request))
        email_address.user = user
        if not super().confirm_email(request, email_address):
            raise ImmediateHttpResponse(restart_response(request))
        first_verified(user)
        PendingSignup.objects.filter(user=user).delete()
        if request.user.is_authenticated:
            request.session.cycle_key()
        return True

    @transaction.atomic
    def login(self, request, user):
        owner = User.objects.select_for_update().filter(pk=user.pk, email=user.email).first()
        if (
            not owner
            or verified_owner(user.email) != owner
            or owner.password != user.password
            or owner.session_generation != user.session_generation
            or (
                getattr(request, "social_claims_verified", False)
                and (owner.is_staff or owner.is_superuser)
            )
            or not current_proof(request, owner)
        ):
            raise ImmediateHttpResponse(restart_response(request))
        first_verified(owner)
        super().login(request, owner)

    @transaction.atomic
    def set_password(self, user, password):
        request = account_context.request
        current = User.objects.select_for_update().get(pk=user.pk)
        if (
            not current.is_active
            or current.email != user.email
            or current.password != user.password
            or current.session_generation != user.session_generation
            or not current_proof(request, current)
        ):
            raise ImmediateHttpResponse(restart_response(request))
        user.set_password(password)
        user.save(update_fields=["password"])
