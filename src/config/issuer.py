from allauth.idp.oidc.adapter import DefaultOIDCAdapter  # type: ignore[import-untyped]
from django.conf import settings


class IssuerAdapter(DefaultOIDCAdapter):
    def get_issuer(self) -> str:
        return settings.AUTH_ISSUER
