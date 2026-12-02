from allauth.idp.oidc.adapter import DefaultOIDCAdapter  # type: ignore[import-untyped]
from django.conf import settings

from domains.identity.models import User
from domains.identity.selectors import account_for_subject


class IssuerAdapter(DefaultOIDCAdapter):
    def get_issuer(self) -> str:
        return settings.AUTH_ISSUER

    def get_user_by_sub(self, client, sub: str) -> User | None:
        return account_for_subject(self.get_issuer(), sub)
