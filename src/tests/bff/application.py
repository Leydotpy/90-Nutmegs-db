"""Single-process reference BFF. Each application owns a private store and registration."""

import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from threading import Lock
from time import time
from urllib.parse import urlencode, urlsplit

import jwt
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse, JsonResponse
from django.utils.html import format_html
from oauthlib.oauth2 import OAuth2Error

from tests.oidc_toolkit.fixtures import Transaction

from .client import IssuerUnavailable
from .guest import bindings


def opaque():
    return secrets.token_urlsafe(32)


@dataclass
class Session:
    csrf: str = field(default_factory=opaque, repr=False)
    key: str = field(default_factory=opaque, repr=False)
    lock: Lock = field(default_factory=Lock, repr=False)
    live: bool = True
    subject: str | None = None
    access: str = field(default="", repr=False)
    refresh: str = field(default="", repr=False)
    renew_at: float = 0
    expires: float = field(default_factory=lambda: time() + 600)
    idle_until: float = field(default_factory=lambda: time() + 600)
    pending: dict = field(default_factory=dict, repr=False)
    guest: str | None = field(default=None, repr=False)
    logout_state: str | None = field(default=None, repr=False)
    revoking: bool = False


def outcome(error, status):
    return JsonResponse({"error": error}, status=status)


def redirect(url):
    return HttpResponse(status=303, headers={"Location": url})


class Application:
    def __init__(self, client):
        self.client = client
        self.vault = {}
        self.lock = Lock()
        idle = settings.ISSUER_CLIENTS[client.id]["idle"]
        if not isinstance(idle, timedelta) or idle <= timedelta(0):
            raise ImproperlyConfigured("An RP requires a positive idle lifetime")
        self.idle_seconds = idle.total_seconds()
        self.endpoints = client.issuer.endpoints

    def remember(self, session, response):
        # Discard abandoned state without waiting on an in-flight callback or renewal.
        with self.lock:
            expired = [s for s in self.vault.values() if min(s.expires, s.idle_until) <= time()]
        for stale in expired:
            if stale.lock.acquire(blocking=False):
                try:
                    if min(stale.expires, stale.idle_until) <= time():
                        self.forget(stale)
                finally:
                    stale.lock.release()
        with self.lock:
            self.vault[session.key] = session
        response.set_cookie(
            self.client.cookie, session.key, secure=True, httponly=True, samesite="Lax", path="/"
        )
        return response

    def forget(self, session):
        with self.lock:
            self.vault.pop(session.key, None)
        session.live = False
        session.access = session.refresh = ""
        session.pending.clear()
        session.guest = None

    def clear(self, response):
        response.delete_cookie(self.client.cookie, path="/", samesite="Lax")
        return response

    def handle(self, request):
        key = request.COOKIES.get(self.client.cookie)
        with self.lock:
            session = self.vault.get(key)
        if not session:
            if request.method == "GET" and request.path in {"/", "/auth/session"}:
                session = Session()
                if self.client.id == "90nutmegs-web":
                    session.guest = bindings.issue()
                return self.remember(session, self.anonymous(request.path, session))
            return outcome("sign_in_required", 401)
        with session.lock:
            if not session.live:
                return outcome("sign_in_required", 401)
            if time() >= min(session.expires, session.idle_until):
                self.forget(session)
                return self.clear(outcome("sign_in_required", 401))
            if request.method == "POST" and (
                request.headers.get("Origin") != self.client.origin
                or not secrets.compare_digest(
                    request.headers.get("X-CSRF-Token", request.POST.get("_csrf", "")).encode(),
                    session.csrf.encode(),
                )
            ):
                return outcome("csrf_failed", 403)
            try:
                return self.route(request, session)
            except IssuerUnavailable:
                return outcome("issuer_unavailable", 503)

    def route(self, request, session):
        path, method = request.path, request.method
        if method == "POST" and path in {"/auth/logout", "/auth/logout/global"}:
            return self.logout(session, path.endswith("/global"))
        if session.revoking:
            return outcome("sign_in_required", 401)
        if method == "GET" and path == "/signed-out":
            state = request.GET.getlist("state")
            if not session.logout_state or state != [session.logout_state]:
                return outcome("invalid_logout", 400)
            self.forget(session)
            return self.clear(JsonResponse({"signed_out": True}))
        if method == "POST" and path == "/auth/sign-in":
            dest = request.POST.getlist("return_to")
            if (
                session.subject
                or len(dest) > 1
                or (dest and dest[0] not in {"/", self.client.landing})
            ):
                return outcome("invalid_return", 400)
            login = Transaction(self.client)
            session.pending = {k: v for k, v in list(session.pending.items())[-7:] if v[2] > time()}
            session.pending[login.state] = (login, dest[0] if dest else "/", time() + 300)
            return redirect(
                self.client.issuer.origin
                + self.endpoints["authorization_endpoint"]
                + "?"
                + urlencode({**login.parameters(), "scope": self.client.scopes})
            )
        if method == "GET" and path == "/auth/callback":
            return self.callback(request, session)
        if (method, path) in {
            ("GET", "/"),
            ("GET", "/auth/session"),
            ("POST", "/auth/refresh"),
            ("GET", self.client.landing),
            ("GET", "/api/proof"),
        }:
            if not session.subject:
                if method == "GET" and path in {"/", "/auth/session"}:
                    return self.anonymous(path, session)
                return outcome("sign_in_required", 401)
            failure = self.check_live(session)
            if failure is not None:
                return failure
            if path == "/api/proof":
                return self.proxy(session)
            return self.summary(session)
        return outcome("method_or_route_unavailable", 405)

    def anonymous(self, path, session):
        if path == "/":
            return HttpResponse(
                format_html(
                    '<form action="/auth/sign-in" method="post"><input type="hidden" name="_csrf" value="{}">'
                    '<input type="hidden" name="return_to" value="{}"><button>Sign in</button></form>',
                    session.csrf,
                    self.client.landing,
                )
            )
        return self.summary(session)

    @staticmethod
    def summary(session):
        data = {"authenticated": bool(session.subject), "csrf": session.csrf}
        if session.subject:
            data["sub"] = session.subject
        return JsonResponse(data)

    def callback(self, request, old):
        fields = request.GET
        if session_fields_invalid(fields):
            return outcome("invalid_callback", 400)
        pending = old.pending.pop(fields["state"], None)
        if not pending or pending[2] <= time():
            return outcome("invalid_callback", 400)
        login, dest, _ = pending
        try:
            code = login.read_callback(request.build_absolute_uri())
        except ValueError, OAuth2Error:
            return outcome("invalid_callback", 400)
        response = login.exchange(self.endpoints["token_endpoint"], code)
        if response.status != 200:
            return outcome("invalid_grant", 400)
        tokens = response.json()
        session = Session()
        self.save_tokens(session, tokens)
        try:
            keys = self.client.issuer.request("GET", self.endpoints["jwks_uri"])
            if keys.status != 200:
                raise IssuerUnavailable
            claims = login.verify_id(tokens["id_token"], keys.json())
            session.subject = claims["sub"]
            identity = self.userinfo(session)
            if (
                claims["aud"] != self.client.id
                or claims.get("azp", self.client.id) != self.client.id
                or identity.status != 200
                or identity.json().get("sub") != session.subject
            ):
                raise ValueError("Invalid subject or client")
            if old.guest:
                result = self.client.bearer(
                    urlsplit(self.client.resource).path,
                    session.access,
                    {"guest_reference": old.guest},
                )
                if result.status >= 500:
                    raise IssuerUnavailable
                if result.status != 200:
                    raise ValueError("Guest binding denied")
        except jwt.PyJWTError, KeyError, ValueError:
            self.client.revoke(session.refresh)
            return outcome("identity_rejected", 400)
        except IssuerUnavailable:
            self.client.revoke(session.refresh)
            raise
        self.forget(old)
        return self.remember(session, redirect(dest))

    def save_tokens(self, session, tokens):
        session.access = tokens["access_token"]
        session.refresh = tokens["refresh_token"]
        now = time()
        session.renew_at = now + max(0, tokens["expires_in"] - 30)
        session.expires = tokens["authorization_expires_at"]
        session.idle_until = min(now + self.idle_seconds, session.expires)

    def userinfo(self, session):
        return self.client.bearer(self.endpoints["userinfo_endpoint"], session.access)

    def close_family(self, session):
        session.revoking = True
        session.access = ""
        if session.refresh:
            self.client.revoke(session.refresh)
        self.forget(session)

    def check_live(self, session):
        if time() >= session.renew_at:
            # All requests for this RP session share the lock held in handle().
            # A timeout is ambiguous after a rotation. Never resend the old refresh grant.
            try:
                response = self.client.post(
                    self.endpoints["token_endpoint"],
                    {
                        "grant_type": "refresh_token",
                        "refresh_token": session.refresh,
                    },
                )
            except IssuerUnavailable:
                self.close_family(session)
                raise
            if response.status != 200:
                self.close_family(session)
                return self.clear(outcome("sign_in_required", 401))
            self.save_tokens(session, response.json())
        identity = self.userinfo(session)
        if identity.status >= 500:
            raise IssuerUnavailable
        if identity.status != 200 or identity.json().get("sub") != session.subject:
            self.close_family(session)
            return self.clear(outcome("sign_in_required", 401))
        session.idle_until = min(time() + self.idle_seconds, session.expires)
        return None

    def proxy(self, session):
        response = self.client.bearer(urlsplit(self.client.resource).path, session.access)
        if response.status >= 500:
            raise IssuerUnavailable
        if response.status == 401:
            self.close_family(session)
            return self.clear(outcome("sign_in_required", 401))
        if response.status == 200 and response.json().get("sub") == session.subject:
            return JsonResponse({"sub": session.subject})
        return outcome("access_denied", 403)

    def logout(self, session, globally):
        if not session.subject:
            return outcome("sign_in_required", 401)
        self.close_family(session)
        if not globally:
            return self.clear(JsonResponse({"signed_out": True}))
        signed_out = Session(logout_state=opaque())
        url = (
            self.client.issuer.origin
            + self.endpoints["end_session_endpoint"]
            + "?"
            + urlencode(
                {
                    "client_id": self.client.id,
                    "post_logout_redirect_uri": self.client.logout,
                    "state": signed_out.logout_state,
                }
            )
        )
        return self.remember(signed_out, redirect(url))


def session_fields_invalid(fields):
    return set(fields) != {"code", "state", "iss"} or any(
        len(values) != 1 or not values[0] for _, values in fields.lists()
    )
