"""Bind the already qualified toolkit grant to the session that authorized it."""

from allauth.usersessions.models import UserSession
from django.db import transaction
from oauth2_provider.models import get_refresh_token_model
from oauthlib.oauth2 import AccessDeniedError

from domains.identity.models import User
from tests.oidc_toolkit.models import GrantWindow
from tests.oidc_toolkit.policy import GrantValidator
from tests.oidc_toolkit.urls import Authorization

from .models import DeviceGrant


class DeviceAuthorization(Authorization):
    def create_authorization_response(self, request, scopes, credentials, allow):
        credentials["origin_device"] = (
            UserSession.objects.filter(user=request.user, session_key=request.session.session_key)
            .values_list("pk", flat=True)
            .first()
        )
        return super().create_authorization_response(request, scopes, credentials, allow)


def live_device(**lookup):
    binding = DeviceGrant.objects.select_related("device").filter(**lookup).first()
    return bool(binding and not binding.device.purge())


class DeviceValidator(GrantValidator):
    @transaction.atomic
    def save_authorization_code(self, client_id, code, request, *args, **kwargs):
        User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        device = UserSession.objects.filter(pk=request.origin_device, user=request.user).first()
        if not device or device.purge():
            raise AccessDeniedError(request=request)
        super().save_authorization_code(client_id, code, request, *args, **kwargs)
        window = GrantWindow.objects.get(
            code__code=code["code"], client=request.client, user=request.user
        )
        DeviceGrant.objects.create(window=window, device=device)

    def validate_code(self, client_id, code, client, request, *args, **kwargs):
        return super().validate_code(
            client_id, code, client, request, *args, **kwargs
        ) and live_device(window=request.grant_window)

    def validate_refresh_token(self, refresh_token, client, request, *args, **kwargs):
        return super().validate_refresh_token(
            refresh_token, client, request, *args, **kwargs
        ) and live_device(window=request.grant_window)

    def validate_bearer_token(self, token, scopes, request):
        if not super().validate_bearer_token(token, scopes, request):
            return False
        families = (
            get_refresh_token_model()
            .objects.filter(access_token=request.access_token, revoked__isnull=True)
            .values("token_family")
        )
        return live_device(
            window__family__in=families, window__user=request.user, window__client=request.client
        )
