"""Keep the vendor API views and serializers, substituting the project's account forms."""

from allauth.headless.account import views
from allauth.headless.account.inputs import ResetPasswordKeyInput
from allauth.headless.constants import Client
from allauth.headless.internal.restkit.response import ErrorResponse
from django.urls import path

from . import account_forms as forms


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


urlpatterns = [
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
