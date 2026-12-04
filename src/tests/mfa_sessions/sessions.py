from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from allauth.account.authentication import get_authentication_records
from allauth.mfa.adapter import DefaultMFAAdapter
from allauth.usersessions.adapter import DefaultUserSessionsAdapter
from allauth.usersessions.models import UserSession
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import logout
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from domains.identity.account_state import primary_sign_in_at
from domains.identity.models import User
from tests.oidc_toolkit.urls import Logout

from .factors import can_remove, credential_origin_matches

ABSOLUTE = timedelta(days=30)
IDLE = timedelta(days=7)
ROOT = "/_allauth/browser/v1/"


class FactorAdapter(DefaultMFAAdapter):
    def encrypt(self, text):
        return Fernet(settings.QUALIFICATION_FACTOR_KEY).encrypt(text.encode()).decode()

    def decrypt(self, encrypted_text):
        return Fernet(settings.QUALIFICATION_FACTOR_KEY).decrypt(encrypted_text.encode()).decode()

    def get_public_key_credential_rp_entity(self):
        return {"id": urlsplit(settings.AUTH_ISSUER).hostname, "name": "90nutmegs"}

    def can_delete_authenticator(self, authenticator):
        return can_remove(authenticator.user, [authenticator.pk])


class DeviceAdapter(DefaultUserSessionsAdapter):
    @transaction.atomic
    def end_sessions(self, sessions):
        devices = list(sessions)
        owners = {device.user_id for device in devices}
        # Grant issuance, refresh, device revocation and global sign-out share this lock.
        list(User.objects.select_for_update(no_key=True).filter(pk__in=owners).order_by("pk"))
        super().end_sessions(devices)


def recently_proved(request):
    now = timezone.now().timestamp()
    return any(
        r.get("reauthenticated")
        and (
            r.get("method") == "password"
            or (r.get("method") == "mfa" and r.get("type") in {"totp", "webauthn"})
        )
        and 0 <= now - r["at"] < 300
        for r in get_authentication_records(request, request.user)
    )


def proof_required():
    return JsonResponse(
        {"status": 401, "errors": [{"code": "reauthentication_required"}]}, status=401
    )


class CentralSessions:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith(("/accounts/", ROOT)) and request.path not in {
            "/authorize/",
            "/logout/",
        }:
            return self.get_response(request)
        if request.user.is_authenticated:
            start = primary_sign_in_at(request)
            now = timezone.now()
            last = (
                datetime.fromtimestamp(
                    request.session.get("central_last_seen", start.timestamp()), UTC
                )
                if start
                else None
            )
            if not start or not last or start > now or now >= min(start + ABSOLUTE, last + IDLE):
                logout(request)
            else:
                request.session["central_last_seen"] = now.timestamp()
                request.session.set_expiry(min(start + ABSOLUTE, now + IDLE))
                # allauth records the device on sign-in. Rebind after Django rotates a session key.
                if not UserSession.objects.filter(
                    user=request.user, session_key=request.session.session_key
                ).exists():
                    UserSession.objects.create_from_request(request)
        path = request.path
        if (
            request.method == "POST"
            and "webauthn" in path
            and not credential_origin_matches(request)
        ):
            return JsonResponse(
                {"status": 400, "errors": [{"code": "invalid_credential_origin"}]}, status=400
            )
        sensitive = path.startswith(ROOT + "account/authenticators/") or (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and path
            in {
                ROOT + "auth/sessions",
                ROOT + "account/email",
                ROOT + "account/password/change",
                ROOT + "account/password/set",
                "/accounts/sessions/",
                "/accounts/email/",
                "/accounts/password/change/",
                "/accounts/password/set/",
            }
        )
        if path.startswith("/accounts/2fa/"):
            sensitive = path not in {
                "/accounts/2fa/authenticate/",
                "/accounts/2fa/reauthenticate/",
                "/accounts/2fa/webauthn/login/",
                "/accounts/2fa/webauthn/reauthenticate/",
            }
        if request.user.is_authenticated and sensitive and not recently_proved(request):
            return proof_required()
        return self.get_response(request)


@transaction.atomic
def end_account_devices(owner_id):
    owner = User.objects.select_for_update(no_key=True).get(pk=owner_id)
    DefaultUserSessionsAdapter().end_sessions(UserSession.objects.filter(user=owner))


class DeviceLogout(Logout):
    @transaction.atomic
    def do_logout(
        self, application=None, post_logout_redirect_uri=None, state=None, token_user=None
    ):
        owner_id = self.request.user.pk
        response = super().do_logout(application, post_logout_redirect_uri, state, token_user)
        if owner_id and response.status_code == 302:
            end_account_devices(owner_id)
        return response


@require_POST
@csrf_protect
@transaction.atomic
def end_all(request):
    if not request.user.is_authenticated or not recently_proved(request):
        return proof_required()
    end_account_devices(request.user.pk)
    logout(request)
    return JsonResponse({"signed_out": True})
