"""Admin identity-only proof and the Listener guest handoff on the real issuer."""

from datetime import UTC, datetime, timedelta

from allauth.account.authentication import get_authentication_records
from allauth.mfa.models import Authenticator
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from oauth2_provider.models import get_refresh_token_model
from oauthlib.oauth2 import AccessDeniedError
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from domains.identity.models import User
from tests.mfa_sessions.grants import DeviceAuthorization, DeviceValidator
from tests.oidc_toolkit.models import GrantWindow
from tests.oidc_toolkit.urls import Resource

from .guest import bindings
from .models import AdminProof

ADMIN = "90nutmegs-admin"


def strong_proof(request):
    if request.user.is_staff:
        for record in reversed(get_authentication_records(request, request.user)):
            if (
                record.get("method") == "mfa"
                and record.get("reauthenticated")
                and record.get("type") in {"totp", "webauthn"}
            ):
                stamp = datetime.fromtimestamp(record["at"], UTC)
                if timedelta(0) <= timezone.now() - stamp < timedelta(minutes=5):
                    return record["id"], stamp
    return None


class Authorization(DeviceAuthorization):
    def staff_eligible(self, request):
        return request.user.is_staff

    def staff_proof(self, request):
        return strong_proof(request)

    def dispatch(self, request, *args, **kwargs):
        fields = request.POST if request.method == "POST" else request.GET
        if fields.get("client_id") == ADMIN and request.user.is_authenticated:
            if not self.staff_eligible(request):
                return JsonResponse({"error": "access_denied"}, status=403)
            if not self.staff_proof(request):
                return JsonResponse({"error": "mfa_reauthentication_required"}, status=403)
        return super().dispatch(request, *args, **kwargs)

    def create_authorization_response(self, request, scopes, credentials, allow):
        if credentials.get("client_id") == ADMIN:
            credentials["staff_proof"] = self.staff_proof(request)
        return super().create_authorization_response(request, scopes, credentials, allow)


class Validator(DeviceValidator):
    def authorization_deadline(self, request, stamp, policy):
        absolute = super().authorization_deadline(request, stamp, policy)
        if request.client.client_id == ADMIN:
            return min(absolute, request.staff_proof[1] + timedelta(minutes=5))
        return absolute

    @transaction.atomic
    def save_authorization_code(self, client_id, code, request, *args, **kwargs):
        if client_id != ADMIN:
            return super().save_authorization_code(client_id, code, request, *args, **kwargs)
        owner = User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        proof = getattr(request, "staff_proof", None)
        if not owner.is_staff or not proof:
            raise AccessDeniedError(request=request)
        factor_id, stamp = proof
        deadline = stamp + timedelta(minutes=5)
        factor = Authenticator.objects.filter(
            pk=factor_id, user=owner, type__in=["totp", "webauthn"]
        ).first()
        if not factor or deadline <= timezone.now():
            raise AccessDeniedError(request=request)
        super().save_authorization_code(client_id, code, request, *args, **kwargs)
        window = GrantWindow.objects.get(code__code=code["code"], client=request.client)
        self.bind_staff_proof(window, factor, stamp)

    def bind_staff_proof(self, window, factor, stamp):
        AdminProof.objects.create(window=window, factor=factor)

    def validate_code(self, client_id, code, client, request, *args, **kwargs):
        return super().validate_code(client_id, code, client, request, *args, **kwargs) and (
            client_id != ADMIN or self.staff_window(request, window=request.grant_window)
        )

    def validate_refresh_token(self, refresh_token, client, request, *args, **kwargs):
        return super().validate_refresh_token(refresh_token, client, request, *args, **kwargs) and (
            client.client_id != ADMIN or self.staff_window(request, window=request.grant_window)
        )

    def validate_bearer_token(self, token, scopes, request):
        if not super().validate_bearer_token(token, scopes, request):
            return False
        if request.client.client_id != ADMIN:
            return True
        families = (
            get_refresh_token_model()
            .objects.filter(access_token=request.access_token, revoked__isnull=True)
            .values("token_family")
        )
        return self.staff_window(request, window__family__in=families)

    @staticmethod
    def staff_window(request, **lookup):
        return (
            request.user.is_staff
            and AdminProof.objects.filter(
                window__user=request.user, window__client=request.client, **lookup
            ).exists()
        )


class ListenerHandoff(Resource):
    def post(self, request, product):
        # The same resource/audience, application and scope checks as the protected GET.
        super().get(request, product)
        if product != "web":
            raise PermissionDenied
        data = request.data
        if not isinstance(data, dict) or set(data) != {"guest_reference"}:
            return Response({"error": "invalid_request"}, status=400)
        reference = data["guest_reference"]
        if not isinstance(reference, str) or not 1 <= len(reference) <= 128:
            return Response({"error": "invalid_request"}, status=400)
        if not bindings.bind(reference, request.user.pk):
            raise PermissionDenied
        return Response({"binding": "accepted"})
