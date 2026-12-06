"""Keep the vendor API views and serializers, substituting the project's account forms."""

from allauth.core import ratelimit
from allauth.headless.account import views
from allauth.headless.account.inputs import ResetPasswordKeyInput
from allauth.headless.constants import Client
from allauth.headless.internal.restkit.response import ErrorResponse
from allauth.headless.socialaccount.response import SocialAccountsResponse
from allauth.headless.socialaccount.views import ManageProvidersView
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.http import HttpResponseNotFound
from django.urls import path

from . import account_forms as forms
from .erasure_view import delete_account
from .social import require_link_owner, unlink


class ResetPasswordView(views.ResetPasswordView):
    input_class = forms.ResetInput

    def get(self, request, *args, **kwargs):
        # allauth counts an invalid GET for real reset flows in its own get().
        if self.process and self.process.user is None:
            check = ResetPasswordKeyInput(
                {"key": request.headers.get("X-Password-Reset-Key", "")}, code=self.process.code
            )
            self.process.record_invalid_attempt()
            return ErrorResponse(request, input=check)
        return super().get(request, *args, **kwargs)


class BrowserConnections(ManageProvidersView):
    def respond_provider_accounts(self, request):
        accounts = SocialAccount.objects.filter(
            user=request.user, provider__in=settings.SOCIAL_REGISTRATIONS
        )
        return SocialAccountsResponse(request, accounts)

    def delete(self, request, *args, **kwargs):
        if response := ratelimit.consume_or_429(request, action="social_unlink"):
            return response
        require_link_owner(request, request.user)
        result = unlink(request, str(self.input.cleaned_data["account"].pk))
        return self.respond_provider_accounts(request) if result.status_code == 302 else result


def redirect_only(request):
    return HttpResponseNotFound()


urlpatterns = [
    path("account/deletion", delete_account),
    path("account/providers", BrowserConnections.as_api_view(client=Client.BROWSER)),
    path("auth/provider/token", redirect_only),
    path("auth/provider/signup", redirect_only),
    path("auth/password/reset", ResetPasswordView.as_api_view(client=Client.BROWSER)),
    path(
        "auth/signup",
        views.SignupView.as_api_view(
            client=Client.BROWSER, input_class={"POST": forms.SignupInput}
        ),
    ),
    path(
        "auth/login",
        views.LoginView.as_api_view(client=Client.BROWSER, input_class=forms.LoginInput),
    ),
    path(
        "auth/code/request",
        views.RequestLoginCodeView.as_api_view(
            client=Client.BROWSER, input_class=forms.LoginCodeForm
        ),
    ),
    path(
        "auth/password/request",
        views.RequestPasswordResetView.as_api_view(
            client=Client.BROWSER, input_class=forms.ResetForm
        ),
    ),
    path(
        "account/email",
        views.ManageEmailView.as_api_view(
            client=Client.BROWSER,
            input_class={
                **views.ManageEmailView.input_class,
                "POST": forms.AddEmailInput,
            },
        ),
    ),
]
