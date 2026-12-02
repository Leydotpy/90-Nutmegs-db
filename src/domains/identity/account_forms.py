from allauth.account import forms as account
from allauth.account.adapter import get_adapter
from allauth.core import context
from allauth.headless.account import inputs
from django import forms
from django.db import transaction
from django.utils import timezone

from .account_state import (
    RESERVATION_AGE,
    account_lock,
    expire_reservation,
    remember_proof,
    verified_owner,
)
from .emails import canonical_email
from .models import PendingSignup, User


class AddressField(forms.CharField):
    def to_python(self, value):
        value = super().to_python(value)
        return canonical_email(value) if value else value


class AddressForm(forms.Form):
    """Use the same IDNA and Unicode mailbox key in browser and headless forms."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("login", "email"):
            field = self.fields.get(name)
            if isinstance(field, forms.EmailField):
                widget = field.widget
                # Native email inputs can reject international local parts before submission.
                widget.input_type = "text"
                widget.attrs["inputmode"] = "email"
                self.fields[name] = AddressField(
                    required=field.required,
                    max_length=254,
                    widget=widget,
                    label=field.label,
                )


class SignupAddress(AddressForm, account.BaseSignupForm):
    def clean_email(self):
        email = self.cleaned_data["email"]
        context.request.account_locks.enter_context(account_lock("email:", email))
        expired = (
            PendingSignup.objects.filter(
                user__email=email, created_at__lte=timezone.now() - RESERVATION_AGE
            )
            .values_list("user_id", flat=True)
            .first()
        )
        if expired:
            expire_reservation(expired)
        return super().clean_email()

    @transaction.atomic
    def save(self, request):
        return super().save(request)


class SignupForm(SignupAddress, account.SignupForm):
    pass


class SignupInput(SignupAddress, inputs.SignupInput):
    def clean(self):
        data = super().clean() or {}
        if data.get("email") and data.get("password"):
            get_adapter().clean_password(data["password"], user=User(email=data["email"]))
        return data


class LoginForm(AddressForm, account.LoginForm):
    def user_credentials(self):
        return {"email": self.cleaned_data["login"], "password": self.cleaned_data["password"]}


class LoginInput(AddressForm, inputs.LoginInput):
    pass


class AddEmailForm(AddressForm, account.AddEmailForm):
    pass


class AddEmailInput(AddressForm, inputs.AddEmailInput):
    pass


class LoginCodeForm(AddressForm, account.RequestLoginCodeForm):
    _user: User | None

    def clean_email(self):
        email = super().clean_email()
        remember_proof(context.request, "login", None)
        if email and self._user:
            user = verified_owner(email)
            self._user = user if user and not (user.is_staff or user.is_superuser) else None
        return email


class ResetForm(AddressForm, account.ResetPasswordForm):
    users: list[User]

    def clean_email(self):
        email = super().clean_email()
        remember_proof(context.request, "reset", None)
        owner = verified_owner(email)
        self.users = (
            [owner]
            if owner and owner in self.users and not (owner.is_staff or owner.is_superuser)
            else []
        )
        return email


class ResetInput(inputs.ResetPasswordInput):
    def clean(self):
        # Validate password policy only after the caller proves ownership.
        if "key" not in self.cleaned_data:
            return self.cleaned_data
        return super().clean()
