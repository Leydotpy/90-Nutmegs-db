"""Exercise the installed allauth subject hooks in their own Django app registry."""

import django
from django.conf import settings
from django.db import transaction


def main() -> None:
    settings.INSTALLED_APPS = [
        *settings.INSTALLED_APPS,
        "allauth",
        "allauth.account",
        "allauth.socialaccount",
        "allauth.idp",
        "allauth.idp.oidc",
    ]
    settings.MIDDLEWARE = [*settings.MIDDLEWARE, "allauth.account.middleware.AccountMiddleware"]
    django.setup()

    from allauth.idp.oidc.adapter import get_adapter
    from allauth.idp.oidc.models import Client
    from allauth.socialaccount.models import SocialAccount

    from domains.identity.models import StatusAction
    from domains.identity.services import set_account_status
    from tests.identity_fixtures import account, status_operator

    with transaction.atomic():
        user = account()
        original = user.email
        adapter = get_adapter()
        assert adapter.get_issuer() == settings.AUTH_ISSUER
        clients = [
            Client(id=name) for name in ("90nutmegs-web", "90nutmegs-studio", "90nutmegs-admin")
        ]
        subject = str(user.pk)
        for client in clients:
            assert adapter.get_user_sub(client, user) == subject
            assert adapter.get_user_by_sub(client, subject) == user
            assert adapter.get_claims("id_token", user, client, ["openid"]) == {"sub": subject}
        social = SocialAccount(user=user, provider="google", uid="provider-user")
        assert adapter.get_user_by_sub(clients[0], social.uid) is None
        user.email = "changed@example.org"
        user.save(update_fields=["email"])
        replacement = account(original)
        assert adapter.get_user_sub(clients[0], replacement) != subject
        assert adapter.get_user_sub(clients[0], user) == subject
        assert adapter.get_user_by_sub(clients[0], subject) == user
        set_account_status(actor=status_operator(), user_id=user.pk, action=StatusAction.SUSPEND)
        assert adapter.get_user_by_sub(clients[0], subject) is None
        transaction.set_rollback(True)


if __name__ == "__main__":
    main()
