"""Owner-only browser command at the central account origin."""

import json
import logging

from allauth.core import ratelimit
from django.contrib.auth import logout
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .browser import account_error
from .lifecycle import request_erasure


@require_POST
@csrf_protect
def delete_account(request):
    if not request.user.is_authenticated or request.headers.get("Authorization"):
        return account_error(request, 401, "authentication_required")
    if response := ratelimit.consume_or_429(request, action="account_deletion"):
        return response
    if request.content_type != "application/json":
        return account_error(request, 415, "json_required")
    try:
        if json.loads(request.body) != {}:
            return account_error(request, 400, "invalid_request")
    except ValueError, UnicodeDecodeError:
        return account_error(request, 400, "invalid_request")
    try:
        case = request_erasure(request)
    except PermissionDenied:
        logging.getLogger(__name__).warning(
            "Account deletion denied", extra={"event": "account_erasure_denied"}
        )
        if request.user.is_staff or request.user.is_superuser:
            return account_error(request, 403, "privileged_account")
        return account_error(request, 401, "reauthentication_required")
    logout(request)
    return JsonResponse(
        {"request_id": str(case.pk), "state": "DELETION_PENDING", "due_at": case.due_at}, status=202
    )
