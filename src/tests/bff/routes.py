from django.conf import settings
from django.http import HttpResponseBadRequest
from django.urls import include, path

from tests.mfa_sessions.urls import account_routes, issuer_routes

from .issuer import Authorization, ListenerHandoff

urlpatterns = [
    path(
        "",
        include(
            (
                [
                    path("authorize/", Authorization.as_view(), name="authorize"),
                    *[route for route in issuer_routes if route.name != "authorize"],
                ],
                "oauth2_provider",
            )
        ),
    ),
    path("proof/<slug:product>/", ListenerHandoff.as_view()),
    *account_routes,
]


class HostRouter:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.build_absolute_uri("/").rstrip("/")
        if origin == settings.AUTH_ISSUER:
            return self.get_response(request)
        app = settings.BFF_HOSTS.get(origin)
        if not app:
            return HttpResponseBadRequest()
        response = app.handle(request)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = (
            "same-origin" if request.path in {"/", "/auth/session"} else "no-referrer"
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response
