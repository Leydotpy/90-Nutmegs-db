from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from api.probes import Live, Ready

urlpatterns = [
    path("accounts/", include("allauth.account.urls")),
    path("accounts/", include("domains.identity.social_urls")),
    path("_allauth/browser/v1/", include("domains.identity.browser_urls")),
    path("_allauth/", include("allauth.headless.urls")),
    path("health/live/", Live.as_view(), name="health-live"),
    path("health/ready/", Ready.as_view(), name="health-ready"),
    path("api/v1/", include("api.v1.urls")),
]
if settings.ENABLE_LOCAL_ADMIN:
    urlpatterns.append(path("admin/", admin.site.urls))
