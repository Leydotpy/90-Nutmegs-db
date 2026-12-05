"""Provider policy implemented at DOT's validator and model extension points."""

from hashlib import sha256

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from oauth2_provider.models import get_access_token_model, get_grant_model, get_refresh_token_model
from oauth2_provider.oauth2_validators import OAuth2Validator
from oauthlib.oauth2 import AccessDeniedError, InvalidGrantError

from domains.identity.account_state import verified_owner
from domains.identity.models import User

from .models import GlobalLogout, GrantWindow


def profile(client_id):
    client = settings.ISSUER_CLIENTS.get(client_id)
    return client if client and client["enabled"] else None


def eligible(user):
    return user is not None and user.is_active and verified_owner(user.email) == user


def refresh_record(value, client):
    # DOT's published refresh model indexes a digest when token storage protection is enabled.
    return (
        get_refresh_token_model()
        .objects.filter(token_checksum=sha256(value.encode()).hexdigest(), application=client)
        .first()
    )


def locked_window(client, **lookup):
    windows = GrantWindow.objects.filter(client=client, issuer=settings.AUTH_ISSUER, **lookup)
    owner = windows.values_list("user_id", flat=True).first()
    if owner is None:
        return None
    # Code exchange, refresh, grant creation and global logout serialize in the same order.
    user = User.objects.select_for_update(no_key=True).filter(pk=owner).first()
    if eligible(user):
        return windows.filter(expires_at__gt=timezone.now()).first()
    return None


def resource_allowed(request_uri, audiences):
    # UserInfo serves only the subject to its own authenticated OIDC client.
    if len(audiences) != 1 or not any(
        p["enabled"] and p["resource"] == audiences[0] for p in settings.ISSUER_CLIENTS.values()
    ):
        return False
    # DOT 3.4.1 passes a relative path to its own UserInfo validator. All routes
    # in this profile have already passed the canonical HTTPS origin check.
    return request_uri in (audiences[0], "/userinfo/", settings.AUTH_ISSUER + "/userinfo/")


class GrantValidator(OAuth2Validator):
    def authenticate_client(self, request, *args, **kwargs):
        if request.client_secret or not request.headers.get("Authorization", "").startswith(
            "Basic "
        ):
            return False
        return super().authenticate_client(request, *args, **kwargs)

    def validate_grant_type(self, client_id, grant_type, client, request, *args, **kwargs):
        return (
            bool(profile(client_id))
            and grant_type in {"authorization_code", "refresh_token"}
            and super().validate_grant_type(client_id, grant_type, client, request, *args, **kwargs)
        )

    def validate_scopes(self, client_id, scopes, client, request, *args, **kwargs):
        policy = profile(client_id)
        return bool(
            policy and "openid" in scopes and set(scopes) <= policy["scopes"]
        ) and super().validate_scopes(client_id, scopes, client, request, *args, **kwargs)

    def authorization_deadline(self, request, stamp, policy):
        return stamp + policy["absolute"]

    @transaction.atomic
    def save_authorization_code(self, client_id, code, request, *args, **kwargs):
        owner = User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        stamp = request.sign_in_time
        now = timezone.now()
        policy = profile(client_id)
        if not policy or not eligible(owner) or not stamp or stamp > now:
            raise AccessDeniedError(request=request)
        deadline = self.authorization_deadline(request, stamp, policy).replace(microsecond=0)
        if (
            deadline <= now
            or GlobalLogout.objects.filter(user=owner, occurred_at__gte=stamp).exists()
        ):
            raise AccessDeniedError(request=request)
        super().save_authorization_code(client_id, code, request, *args, **kwargs)
        grant = get_grant_model().objects.get(
            code=code["code"], application=request.client, user=owner
        )
        GrantWindow.objects.create(
            code=grant,
            user=owner,
            client=request.client,
            issuer=settings.AUTH_ISSUER,
            authenticated_at=stamp,
            expires_at=deadline,
        )

    def validate_code(self, client_id, code, client, request, *args, **kwargs):
        window = locked_window(client, code__code=code)
        if not window or not super().validate_code(
            client_id, code, client, request, *args, **kwargs
        ):
            return False
        request.grant_window = window
        return True

    def validate_refresh_token(self, refresh_token, client, request, *args, **kwargs):
        record = refresh_record(refresh_token, client)
        if record is None or record.token_family is None:
            return False
        window = locked_window(client, family=record.token_family)
        if not window:
            return False
        # DOT must see spent tokens even after the idle limit, to revoke descendants on reuse.
        if not super().validate_refresh_token(refresh_token, client, request, *args, **kwargs):
            return False
        if record.created + profile(client.client_id)["idle"] <= timezone.now():
            return False
        request.grant_window = window
        return True

    def get_id_token_dictionary(self, token, token_handler, request):
        claims, expires = super().get_id_token_dictionary(token, token_handler, request)
        window = request.grant_window
        expires = min(expires, window.expires_at)
        claims.update(
            auth_time=int(window.authenticated_at.timestamp()), exp=int(expires.timestamp())
        )
        return claims, expires

    def _save_bearer_token(self, token, request, *args, **kwargs):
        # DOT explicitly designates this hook for additions inside its own storage transaction.
        window = request.grant_window
        remaining = int((window.expires_at - timezone.now()).total_seconds())
        if remaining < 1:
            raise InvalidGrantError(request=request)
        policy = profile(request.client.client_id)
        token["expires_in"] = min(token["expires_in"], remaining)
        token["authorization_expires_at"] = int(window.expires_at.timestamp())
        token["refresh_expires_in"] = min(remaining, int(policy["idle"].total_seconds()))
        super()._save_bearer_token(token, request, *args, **kwargs)
        record = refresh_record(token["refresh_token"], request.client)
        if (
            not record
            or not record.token_family
            or (window.family and window.family != record.token_family)
        ):
            raise InvalidGrantError(request=request)
        if window.family is None:
            window.family = record.token_family
            window.save(update_fields=["family"])
        get_access_token_model().objects.filter(
            pk=record.access_token_id, expires__gt=window.expires_at
        ).update(expires=window.expires_at)

    def validate_bearer_token(self, token, scopes, request):
        if not super().validate_bearer_token(token, scopes, request):
            return False
        client = request.client
        policy = profile(client.client_id)
        if (
            not policy
            or request.access_token.resource != [policy["resource"]]
            or not eligible(request.user)
        ):
            return False
        families = (
            get_refresh_token_model()
            .objects.filter(access_token=request.access_token, revoked__isnull=True)
            .values("token_family")
        )
        return GrantWindow.objects.filter(
            family__in=families,
            client=client,
            user=request.user,
            issuer=settings.AUTH_ISSUER,
            expires_at__gt=timezone.now(),
        ).exists()

    @transaction.atomic
    def revoke_token(self, token, token_type_hint, request, *args, **kwargs):
        # A local sign-out can overlap a rotation. Close the owning family even for
        # a refresh credential already rotated by another in-flight request.
        record = refresh_record(token, request.client)
        if record and record.token_family:
            window = locked_window(request.client, family=record.token_family)
            if window:
                get_refresh_token_model().revoke_family(record.token_family)
                window.delete()
        return super().revoke_token(token, token_type_hint, request, *args, **kwargs)

    def validate_jwt_bearer_token(self, token, scopes, request):
        return False
