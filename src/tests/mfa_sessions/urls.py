from allauth.headless.constants import Client
from allauth.mfa.models import Authenticator
from allauth.mfa.totp.views import deactivate_totp
from allauth.mfa.webauthn.views import remove_webauthn
from django.urls import include, path

from tests.oidc_toolkit.urls import Resource, routes

from .factors import KeyView, TotpView, guard_html_removal
from .grants import DeviceAuthorization
from .sessions import DeviceLogout, end_all

issuer_routes = [
    path("authorize/", DeviceAuthorization.as_view(), name="authorize"),
    path("logout/", DeviceLogout.as_view(), name="rp-initiated-logout"),
    *[route for route in routes if route.name not in {"authorize", "rp-initiated-logout"}],
]
account_routes = [
    path("_allauth/browser/v1/auth/sessions/end-all", end_all),
    path(
        "_allauth/browser/v1/account/authenticators/totp",
        TotpView.as_api_view(client=Client.BROWSER),
    ),
    path(
        "_allauth/browser/v1/account/authenticators/webauthn",
        KeyView.as_api_view(client=Client.BROWSER),
    ),
    path(
        "accounts/2fa/totp/deactivate/",
        guard_html_removal(deactivate_totp, Authenticator.Type.TOTP),
    ),
    path(
        "accounts/2fa/webauthn/keys/<int:pk>/remove/",
        guard_html_removal(remove_webauthn, Authenticator.Type.WEBAUTHN),
    ),
    path("accounts/2fa/", include("allauth.mfa.urls")),
    path("accounts/sessions/", include("allauth.usersessions.urls")),
    path("", include("config.urls")),
]

urlpatterns = [
    path("", include((issuer_routes, "oauth2_provider"))),
    path("proof/<slug:product>/", Resource.as_view()),
    *account_routes,
]
