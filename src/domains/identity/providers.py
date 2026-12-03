"""Google and Apple authorization-code flows using the installed allauth providers."""

import jwt
from allauth.account.models import EmailAddress
from allauth.core import ratelimit
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.core.internal.datakit import parse_bool_safely
from allauth.socialaccount import app_settings
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.apple.provider import AppleProvider
from allauth.socialaccount.providers.apple.views import AppleOAuth2Adapter
from allauth.socialaccount.providers.google import views as google
from allauth.socialaccount.providers.google.provider import GoogleProvider
from allauth.socialaccount.providers.oauth2.client import OAuth2Error
from allauth.socialaccount.providers.oauth2.provider import OAuth2Provider
from allauth.socialaccount.providers.oauth2.views import OAuth2Adapter, OAuth2CallbackView
from django.conf import settings
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils.crypto import constant_time_compare, get_random_string

from .emails import canonical_email
from .social import require_link_owner, social_error, subject_lock


class CentralRedirect(OAuth2Provider):
    supports_token_authentication = False

    def redirect(self, request, process, next_url=None, data=None, **kwargs):
        if response := ratelimit.consume_or_429(request, action="social_start"):
            return response
        if process not in ("login", "connect") or request.method != "POST":
            return social_error(request, "restart", 400)
        if process == "connect":
            require_link_owner(request, request.user)
            owner = [str(request.user.pk), request.user.email, request.user.get_session_auth_hash()]
            destination = reverse("socialaccount_connections")
        else:
            if request.user.is_authenticated:
                return social_error(request, "conflict", 409)
            owner = None
            destination = reverse("account_email")
        if next_url and next_url not in (destination, settings.AUTH_ISSUER + destination):
            return social_error(request, "restart", 400)
        nonce = get_random_string(40)
        state_data = {
            "nonce": nonce,
            "client": self.app.client_id,
            "issuer": settings.AUTH_ISSUER,
            "owner": owner,
        }
        params = {"nonce": nonce}
        if self.id == "apple":
            # Request only a code in the cross-site form. Identity comes from the back channel.
            params["response_type"] = "code"
        return super().redirect(
            request,
            process,
            next_url=destination,
            data=state_data,
            scope=self.get_scope(),
            auth_params=params,
        )


class SignedCodeResponse(OAuth2Adapter):
    def get_callback_url(self, request, app):
        return settings.AUTH_ISSUER + reverse(self.provider_id + "_callback")

    def get_access_token_data(self, request, app, client, pkce_code_verifier=None):
        # Apple and Google must both supply the identity token in the server exchange.
        return OAuth2Adapter.get_access_token_data(self, request, app, client, pkce_code_verifier)

    def parse_token(self, data):
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("access_token"), str)
            or not data["access_token"]
        ):
            raise OAuth2Error("Invalid provider response")
        return OAuth2Adapter.parse_token(self, {"access_token": data["access_token"]})

    def complete_login(self, request, app, token, **kwargs):
        encoded = kwargs["response"].get("id_token")
        try:
            header = jwt.get_unverified_header(encoded)
            if (
                header.get("alg") != "RS256"
                or not isinstance(header.get("kid"), str)
                or not header["kid"]
            ):
                raise OAuth2Error("Unexpected signing key")
            claims = self.verified_claims(app, encoded)
        except jwt.PyJWTError, ValueError, KeyError, TypeError, AttributeError:
            raise OAuth2Error("Invalid provider response") from None
        uid = claims.get("sub")
        nonce = claims.get("nonce")
        if (
            not isinstance(uid, str)
            or not uid
            or not uid.isprintable()
            or len(uid) > app_settings.UID_MAX_LENGTH
            or not isinstance(claims.get("exp"), int)
            or not isinstance(claims.get("iat"), int)
            or claims.get("aud") != app.client_id
            or claims.get("azp", app.client_id) != app.client_id
            or not isinstance(nonce, str)
            or not constant_time_compare(nonce, request.social_state["data"]["nonce"])
        ):
            raise OAuth2Error("Identity claims do not match the initiating request")

        request.account_locks.enter_context(subject_lock(self.provider_id, uid))
        existing = (
            SocialAccount.objects.select_related("user")
            .filter(provider=self.provider_id, uid=uid)
            .first()
        )
        if existing and request.social_state["process"] == "login":
            if not existing.user.is_active or existing.user.is_staff or existing.user.is_superuser:
                raise ImmediateHttpResponse(social_error(request, "recover", 409))
        if (
            request.social_state["process"] == "connect"
            and existing
            and existing.user_id != request.user.pk
        ):
            raise ImmediateHttpResponse(social_error(request, "conflict", 409))
        login = self.get_provider().sociallogin_from_response(request, {"sub": uid})
        login.account.extra_data = {}
        email = claims.get("email")
        if not existing and request.social_state["process"] == "login" and isinstance(email, str):
            try:
                mailbox = canonical_email(email)
            except ValidationError:
                pass
            else:
                login.user.email = mailbox
                login.email_addresses = [
                    EmailAddress(
                        email=mailbox,
                        primary=True,
                        verified=parse_bool_safely(claims.get("email_verified")),
                    )
                ]
        request.social_claims_verified = True
        return login


class GoogleCode(SignedCodeResponse, google.GoogleOAuth2Adapter):
    def verified_claims(self, app, encoded):
        return google._verify_and_decode(app, encoded, verify_signature=True)


class AppleCode(SignedCodeResponse, AppleOAuth2Adapter):
    def verified_claims(self, app, encoded):
        return self.get_verified_identity_data(self.get_provider(), encoded)


class Google(CentralRedirect, GoogleProvider):
    oauth2_adapter_class = GoogleCode


class Apple(CentralRedirect, AppleProvider):
    oauth2_adapter_class = AppleCode


class CentralCallback(OAuth2CallbackView):
    def _get_state(self, request, provider):
        if response := ratelimit.consume_or_429(request, action="social_callback", limit_get=True):
            return None, response
        state, response = super()._get_state(request, provider)
        if response:
            return None, response
        data = state.get("data") or {}
        if (
            not data.get("nonce")
            or data.get("client") != provider.app.client_id
            or data.get("issuer") != settings.AUTH_ISSUER
        ):
            return None, social_error(request, "restart", 400)
        if state.get("process") == "connect" and data.get("owner"):
            require_link_owner(request, request.user, data["owner"])
        elif (
            state.get("process") != "login"
            or request.user.is_authenticated
            or data.get("owner") is not None
        ):
            return None, social_error(request, "restart", 400)
        request.social_state = state
        return state, None
