from uuid import UUID, uuid4

from allauth.socialaccount.models import SocialAccount, SocialApp, SocialToken
from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.db import transaction

from config.telemetry import correlation_id

from .models import StatusAction, User
from .services import set_account_status


class EmailAdminLoginForm(AdminAuthenticationForm):
    # The stock username widget applies NFKC. Our email key preserves NFC distinctions.
    username = forms.CharField(
        label="Email address",
        widget=forms.TextInput(
            attrs={
                "autofocus": True,
                "autocomplete": "username",
                "inputmode": "email",
            }
        ),
    )


admin.site.login_form = EmailAdminLoginForm


class CreateUserForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ("email",)


class EditUserForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    model = User
    add_form = CreateUserForm
    form = EditUserForm
    ordering = ("email",)
    list_display = ("email", "is_active", "is_staff")
    search_fields = ("email",)
    readonly_fields = ("id", "date_joined", "last_login", "is_active")
    actions = ("activate_accounts", "suspend_accounts")
    fieldsets = (
        (None, {"fields": ("id", "email", "password")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("date_joined", "last_login")}),
    )
    add_fieldsets = ((None, {"fields": ("email", "usable_password", "password1", "password2")}),)

    def has_change_permission(self, request, obj=None):
        # The full credentials form also grants groups and superuser status.
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_manage_status_permission(self, request):
        return request.user.is_staff and request.user.has_perm("identity.manage_account_status")

    @admin.action(permissions=["manage_status"], description="Activate selected accounts")
    def activate_accounts(self, request, queryset):
        self._set_status(request, queryset, StatusAction.ACTIVATE)

    @admin.action(permissions=["manage_status"], description="Suspend selected accounts")
    def suspend_accounts(self, request, queryset):
        self._set_status(request, queryset, StatusAction.SUSPEND)

    @transaction.atomic
    def _set_status(self, request, queryset, action):
        reference = correlation_id.get()
        reference_id = UUID(reference) if reference else uuid4()
        selected = list(queryset.order_by("pk").values_list("pk", flat=True))
        # Lock the complete selection and operator in one order before changing any row.
        list(
            User.objects.select_for_update()
            .filter(pk__in=[*selected, request.user.pk])
            .order_by("pk")
            .values_list("pk", flat=True)
        )
        changed = sum(
            set_account_status(
                actor=request.user, user_id=user_id, action=action, correlation_id=reference_id
            )
            for user_id in selected
        )
        self.message_user(request, f"Updated {changed} account(s).")


# Registration and identity bindings have dedicated server-side owners.
admin.site.unregister((SocialApp, SocialToken, SocialAccount))
