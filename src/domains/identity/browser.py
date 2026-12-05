import logging
from contextlib import ExitStack
from smtplib import SMTPException
from urllib.parse import urlsplit

from django.conf import settings
from django.db import InterfaceError, OperationalError
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseNotFound, JsonResponse
from django.shortcuts import render
from redis.exceptions import RedisError

from .account_state import account_lock, proof_is_current, verified_owner
from .models import User

_BROWSER = "/_allauth/browser/v1/"
_PROOF_PATHS = {
    _BROWSER + "auth/code/confirm": "login",
    "/accounts/login/code/confirm/": "login",
    _BROWSER + "auth/password/reset": "reset",
    "/accounts/password/reset/confirm/": "reset",
    "/accounts/password/reset/complete/": "reset",
    _BROWSER + "auth/email/verify": "verify",
    "/accounts/confirm-email/": "verify",
}


def same_origin(url: str) -> bool:
    try:
        actual, issuer = urlsplit(url), urlsplit(settings.AUTH_ISSUER)

        def origin(parts):
            port = (
                parts.port
                if parts.port is not None
                else {"http": 80, "https": 443}.get(parts.scheme)
            )
            return parts.scheme, parts.hostname, port

        return (
            actual.username is None and actual.password is None and origin(actual) == origin(issuer)
        )
    except ValueError:
        return False


def account_error(request, status: int, code: str):
    if request.path_info.startswith("/accounts/"):
        if status == 503:
            return HttpResponse(
                "Accounts are temporarily unavailable. Try again in a few minutes.",
                status=status,
                content_type="text/plain",
            )
        return render(request, "identity/account_error.html", status=status)
    return JsonResponse({"status": status, "errors": [{"code": code}]}, status=status)


def current_proof(request, user):
    purpose = _PROOF_PATHS.get(request.path_info)
    if not purpose:
        return True
    stamp = request.session.get(f"identity_proof_{purpose}")
    if not stamp or not proof_is_current(stamp, user):
        return False
    if purpose == "verify":
        return True
    return not (user.is_staff or user.is_superuser) and verified_owner(user.email) == user


def restart_response(request):
    return account_error(request, 409, "restart_flow")


def deliver_account_mail(message):
    try:
        message.send()
    except OSError, SMTPException:
        # SMTP exceptions can include the envelope recipient or message content.
        logging.getLogger(__name__).error(
            "Account email delivery failed", extra={"event": "account_mail_delivery_failed"}
        )


class AccountBoundary:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path_info.startswith(("/accounts/", "/_allauth/")):
            return self.get_response(request)
        if not same_origin(request.build_absolute_uri("/")):
            return HttpResponseNotFound()
        origin = request.headers.get("Origin")
        apple_post = (
            request.method == "POST"
            and request.path_info == "/accounts/apple/login/callback/"
            and origin == "https://appleid.apple.com"
        )
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and origin
            and not same_origin(origin)
            and not apple_post
        ):
            return HttpResponseForbidden()
        try:
            with ExitStack() as locks:
                request.account_locks = locks
                request.account_mail = []
                cookie = request.COOKIES.get(settings.SESSION_COOKIE_NAME)
                if cookie:
                    # Hold until Django has saved or rotated the authoritative session.
                    locks.enter_context(account_lock("session:", cookie))
                response = self.get_response(request)
        except OperationalError, InterfaceError, RedisError:
            response = account_error(request, 503, "temporarily_unavailable")
        if response.status_code < 500:
            for message in request.account_mail:
                deliver_account_mail(message)
        response["Cache-Control"] = "no-store, private"
        # Chromium sends a null Origin for native form navigation under no-referrer.
        # A same-origin login form keeps its real Origin and withholds external referrers.
        login_form = (
            request.method == "GET"
            and request.path_info == "/accounts/login/"
            and response.status_code == 200
            and response.get("Content-Type", "").startswith("text/html")
        )
        response["Referrer-Policy"] = "same-origin" if login_form else "no-referrer"
        return response

    def process_exception(self, request, exception):
        if hasattr(request, "account_locks") and isinstance(
            exception, (OperationalError, InterfaceError, RedisError)
        ):
            return account_error(request, 503, "temporarily_unavailable")
        return None

    def process_view(self, request, view, args, kwargs):
        purpose = _PROOF_PATHS.get(request.path_info)
        if purpose:
            stamp = request.session.get(f"identity_proof_{purpose}")
            if stamp:
                request.account_locks.enter_context(account_lock("proof:", stamp[0]))
                user = User.objects.filter(pk=stamp[0]).first()
                if not user or not current_proof(request, user):
                    return restart_response(request)
        return None
