from urllib.parse import urlencode

from allauth.account.decorators import login_required
from allauth.core import ratelimit
from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.base.utils import respond_to_login_on_get
from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .providers import AppleCode, CentralCallback, GoogleCode
from .social import require_link_owner, social_error, unlink


def registered(provider):
    if provider not in settings.SOCIAL_REGISTRATIONS:
        raise Http404


@require_http_methods(["GET", "POST"])
def start(request, provider):
    registered(provider)
    upstream = get_adapter().get_provider(request, provider)
    process = request.GET.get("process", "login")
    if response := respond_to_login_on_get(request, upstream):
        return response
    return upstream.redirect(request, process, next_url=request.GET.get("next"))


@require_GET
def callback(request, provider):
    registered(provider)
    adapter = {"google": GoogleCode, "apple": AppleCode}[provider]
    return CentralCallback.adapter_view(adapter)(request)


@csrf_exempt
@require_POST
def apple_form(request):
    # A Lax session cookie is absent from Apple's cross-site POST. Carry only the
    # code and state to a fixed same-site GET where allauth consumes the original session state.
    registered("apple")
    if response := ratelimit.consume_or_429(request, action="social_callback"):
        return response
    state = request.POST.get("state")
    if not state or len(state) > 128:
        return social_error(request, "restart", 400)
    values = {"state": state}
    for key in ("code", "error"):
        if value := request.POST.get(key):
            if len(value) > 4096:
                return social_error(request, "restart", 400)
            values[key] = value
    if len(values) != 2:
        return social_error(request, "restart", 400)
    response = HttpResponseRedirect(reverse("apple_finish_callback") + "?" + urlencode(values))
    response.status_code = 303
    return response


@login_required
@require_http_methods(["GET", "POST"])
def connections(request):
    if request.method == "POST":
        if response := ratelimit.consume_or_429(request, action="social_unlink"):
            return response
        require_link_owner(request, request.user)
        return unlink(request, request.POST.get("account"))
    links = SocialAccount.objects.filter(user=request.user).order_by("provider", "pk")
    return render(
        request,
        "identity/social_connections.html",
        {"links": links, "providers": get_adapter().list_providers(request)},
    )


urlpatterns = [
    path("google/login/", start, {"provider": "google"}, name="google_login"),
    path("google/login/callback/", callback, {"provider": "google"}, name="google_callback"),
    path("apple/login/", start, {"provider": "apple"}, name="apple_login"),
    path("apple/login/callback/", apple_form, name="apple_callback"),
    path(
        "apple/login/callback/finish/",
        callback,
        {"provider": "apple"},
        name="apple_finish_callback",
    ),
    path("3rdparty/", connections, name="socialaccount_connections"),
]
