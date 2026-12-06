from django.urls import include, path

from domains.identity.admin import StaffAuditSite
from tests.bff.issuer import ListenerHandoff
from tests.mfa_sessions.urls import account_routes, issuer_routes

from .issuer import Authorization, console_access
from .views import StaffResource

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
    path("api/v1/staff/", StaffResource.as_view()),
    path("admin/", StaffAuditSite(console_access).urls),
    path("proof/<slug:product>/", ListenerHandoff.as_view()),
    *account_routes,
]
