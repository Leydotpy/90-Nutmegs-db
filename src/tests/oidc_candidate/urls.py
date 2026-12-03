"""In-process test routes. The application URL configuration does not include these."""

from allauth.idp.oidc.contrib.rest_framework.authentication import TokenAuthentication
from allauth.idp.oidc.contrib.rest_framework.permissions import TokenPermission
from allauth.idp.oidc.models import Token
from django.urls import include, path
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView


class Bearer(TokenAuthentication):
    def authenticate(self, request):
        principal = super().authenticate(request)
        if principal is None:
            raise AuthenticationFailed()
        user, token = principal
        if token is None or token.type != Token.Type.ACCESS_TOKEN or not user or not user.is_active:
            raise AuthenticationFailed()
        return user, token

    def authenticate_header(self, request):
        return "Bearer"


class Resource(APIView):
    authentication_classes = [Bearer]
    permission_classes = [TokenPermission.has_scope("qualification.read")]

    def get(self, request, product):
        expected = request.build_absolute_uri(request.path)
        token = request.auth
        if token.client_id != f"90nutmegs-{product}" or token.get_resources() != [expected]:
            raise PermissionDenied
        return Response({"sub": str(request.user.pk)})


urlpatterns = [
    path("", include("allauth.idp.urls")),
    path("proof/<slug:product>/", Resource.as_view()),
    path("", include("config.urls")),
]
