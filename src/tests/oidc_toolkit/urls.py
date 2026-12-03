"""Only this opt-in profile mounts the candidate issuer and three proof resources."""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

from allauth.account.authentication import get_authentication_records
from django.conf import settings
from django.db import transaction
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.urls import include, path, reverse
from django.utils import timezone
from oauth2_provider import views
from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from oauth2_provider.exceptions import InvalidOIDCRedirectURIError
from oauth2_provider.models import get_application_model
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.identity.models import User

from .models import GlobalLogout, GrantWindow
from .policy import profile


class CanonicalOrigin:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.build_absolute_uri("/") != settings.AUTH_ISSUER + "/":
            return HttpResponseBadRequest()
        return self.get_response(request)


class Authorization(views.AuthorizationView):
    # Preserve what the RP requested across the native consent form. The browser
    # can refuse or narrow consent. Several sign-in tabs can coexist.
    consent_fields = (
        "client_id",
        "redirect_uri",
        "resource",
        "nonce",
        "code_challenge",
        "code_challenge_method",
        "response_type",
    )

    def dispatch(self, request, *args, **kwargs):
        fields = request.POST if request.method == "POST" else request.GET
        client_id = fields.get("client_id")
        policy = profile(client_id)
        client = get_application_model().objects.filter(client_id=client_id).first()
        if (
            not policy
            or not client
            or not (
                client.client_type == client.CLIENT_CONFIDENTIAL
                and client.algorithm == client.RS256_ALGORITHM
                and client.authorization_grant_type == client.GRANT_AUTHORIZATION_CODE
                and fields.get("redirect_uri") in client.redirect_uris.split()
                and fields.get("resource") == policy["resource"]
                and fields.get("response_type") == "code"
                and fields.get("code_challenge_method") == "S256"
                and fields.get("code_challenge")
                and fields.get("state")
                and fields.get("nonce")
                and all(len(values) == 1 for _, values in fields.lists())
            )
        ):
            return HttpResponseBadRequest()
        terms = {key: fields.get(key) for key in self.consent_fields}
        scopes = fields.get("scope", "").split()
        state = fields["state"]
        pending = dict(request.session.get("oidc_pending_consent", {}))
        now = timezone.now().timestamp()
        if request.method == "POST":
            original = pending.pop(state, None)
            request.session["oidc_pending_consent"] = pending
            if (
                not original
                or original["expires"] <= now
                or original["terms"] != terms
                or not set(scopes) <= set(original["scopes"])
            ):
                return HttpResponseBadRequest()
        response = super().dispatch(request, *args, **kwargs)
        if request.method == "GET" and (getattr(response, "context_data", None) or {}).get("form"):
            pending = {
                key: entry for key, entry in list(pending.items())[-7:] if entry["expires"] > now
            }
            pending[state] = {"terms": terms, "scopes": scopes, "expires": now + 600}
            request.session["oidc_pending_consent"] = pending
        return response

    def create_authorization_response(self, request, scopes, credentials, allow):
        records = get_authentication_records(request, request.user)
        stamps = [
            r["at"]
            for r in records
            if r.get("method") in {"password", "code", "socialaccount"}
            and isinstance(r.get("at"), (int, float))
        ]
        credentials["sign_in_time"] = datetime.fromtimestamp(min(stamps), UTC) if stamps else None
        now = timezone.now()
        if stamps:
            last = request.session.get("oidc_last_authorization", min(stamps))
            if now.timestamp() - last >= timedelta(days=7).total_seconds():
                credentials["sign_in_time"] = None
        result = super().create_authorization_response(request, scopes, credentials, allow)
        if result[0] and "code" in parse_qs(urlsplit(result[0]).query):
            request.session["oidc_last_authorization"] = now.timestamp()
        return result


class Token(views.TokenView):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class Logout(views.RPInitiatedLogoutView):
    def validate_post_logout_redirect_uri(self, application, post_logout_redirect_uri):
        super().validate_post_logout_redirect_uri(application, post_logout_redirect_uri)
        if (
            post_logout_redirect_uri
            and post_logout_redirect_uri not in application.post_logout_redirect_uris.split()
        ):
            raise InvalidOIDCRedirectURIError()

    @transaction.atomic
    def do_logout(
        self, application=None, post_logout_redirect_uri=None, state=None, token_user=None
    ):
        owner = self.request.user
        if (
            self.request.method != "POST"
            or not owner.is_authenticated
            or (token_user and token_user != owner)
        ):
            return HttpResponseForbidden()
        User.objects.select_for_update(no_key=True).get(pk=owner.pk)
        GlobalLogout.objects.update_or_create(user=owner, defaults={"occurred_at": timezone.now()})
        GrantWindow.objects.filter(user=owner).delete()
        return super().do_logout(application, post_logout_redirect_uri, state, token_user)


class Discovery(views.ConnectDiscoveryInfoView):
    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        data = json.loads(response.content)
        data.update(
            grant_types_supported=["authorization_code", "refresh_token"],
            id_token_signing_alg_values_supported=["RS256"],
            revocation_endpoint=settings.AUTH_ISSUER + reverse("oauth2_provider:revoke-token"),
        )
        return JsonResponse(data)


class Resource(APIView):
    authentication_classes = [OAuth2Authentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, product):
        token = request.auth
        if token.application.client_id != "90nutmegs-" + product or not token.allow_scopes(
            ["qualification.read"]
        ):
            raise PermissionDenied
        return Response({"sub": str(request.user.pk)})


routes = [
    path(
        ".well-known/openid-configuration", Discovery.as_view(), name="oidc-connect-discovery-info"
    ),
    path(".well-known/jwks.json", views.JwksInfoView.as_view(), name="jwks-info"),
    path("authorize/", Authorization.as_view(), name="authorize"),
    path("token/", Token.as_view(), name="token"),
    path("revoke/", views.RevokeTokenView.as_view(), name="revoke-token"),
    path("userinfo/", views.UserInfoView.as_view(), name="user-info"),
    path("logout/", Logout.as_view(), name="rp-initiated-logout"),
]
urlpatterns = [
    path("", include((routes, "oauth2_provider"))),
    path("proof/<slug:product>/", Resource.as_view()),
    path("", include("config.urls")),
]
