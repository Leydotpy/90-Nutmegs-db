"""Authenticated qualification adapter for the v1 staff resource."""

import logging
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied
from django.db import InterfaceError, OperationalError
from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from redis.exceptions import RedisError
from rest_framework.exceptions import ParseError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from config.telemetry import request_id
from domains.identity.models import StaffAccessRequest, StaffAudit, StaffRole
from domains.identity.staff import (
    Capability,
    IdempotencyConflict,
    StaffConflict,
    approve,
    deprovision,
    propose,
    require_capability,
)

from .issuer import bearer_proof, live_proof


def uuid_value(value):
    if not isinstance(value, str):
        raise ParseError()
    try:
        return UUID(value)
    except ValueError as exc:
        raise ParseError() from exc


class StaffWriteThrottle(UserRateThrottle):
    scope = "staff_changes"
    rate = "30/min"

    def allow_request(self, request, view):
        return request.method != "POST" or super().allow_request(request, view)


class StaffResource(APIView):
    throttle_classes = [StaffWriteThrottle]
    authentication_classes = [OAuth2Authentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, (InterfaceError, OperationalError, RedisError)):
            return Response({"error": "temporarily_unavailable"}, status=503)
        response = super().handle_exception(exc)
        if response.status_code in (401, 403, 429):
            logging.getLogger(__name__).warning(
                "Staff access denied", extra={"event": "staff_access_denied"}
            )
        return response

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if response.status_code >= 400:
            body = response.data if isinstance(response.data, dict) else {}
            code = body.get("error") or {
                400: "invalid_request",
                401: "invalid_credential",
                403: "access_denied",
                404: "not_found",
                405: "method_not_allowed",
                429: "rate_limited",
                503: "temporarily_unavailable",
            }.get(response.status_code, "request_failed")
            message = {
                "access_denied": "Staff authorization is required.",
                "invalid_credential": "Sign in again.",
                "staff_change_conflict": "The staff decision is stale or already completed.",
                "idempotency_conflict": "The retry key belongs to a different request.",
            }.get(code, "The request could not be completed.")
            response.data = {
                "error": {"code": code, "message": message, "details": {}},
                "request_id": request_id.get() or str(uuid4()),
            }
        response["Cache-Control"] = "no-store, private"
        return response

    def get(self, request):
        proof = bearer_proof(request.auth, "staff.read")
        query = request.query_params
        if set(query) == {"request"} and len(query.getlist("request")) == 1:
            try:
                key = UUID(query["request"])
            except ValueError:
                return Response({"error": "invalid_request"}, status=400)
            manager = bearer_proof(request.auth, "staff.manage")
            change = StaffAccessRequest.objects.filter(pk=key).first()
            if not change or change.subject_id == manager.user_id:
                return Response({"error": "not_found"}, status=404)
            capability = (
                Capability.EMERGENCY if change.role == StaffRole.RESPONDER else Capability.GRANT
            )
            try:
                require_capability(manager, capability)
            except PermissionDenied:
                return Response({"error": "not_found"}, status=404)
            return Response(
                {
                    "request": str(change.pk),
                    "requester": str(change.requester_id),
                    "subject": str(change.subject_id),
                    "role": change.role,
                    "factor": change.factor_id,
                    "ticket": str(change.ticket),
                    "expires_at": change.expires_at,
                    "approved_at": change.approved_at,
                }
            )
        if not query:
            return Response({"sub": str(proof.user_id)})
        if (
            set(query) - {"view", "before"}
            or query.get("view") != "audit"
            or any(len(values) != 1 for _, values in query.lists())
        ):
            return Response({"error": "invalid_request"}, status=400)
        require_capability(proof, Capability.AUDIT)
        entries = StaffAudit.objects.order_by("-id")
        if "before" in query:
            value = query["before"]
            if (
                not value.isascii()
                or not value.isdecimal()
                or len(value) > 19
                or int(value) >= 2**63
            ):
                return Response({"error": "invalid_request"}, status=400)
            entries = entries.filter(pk__lt=int(value))
        rows = list(
            entries.values(
                "id",
                "actor_id",
                "subject_id",
                "action",
                "role",
                "ticket",
                "request_id",
                "correlation_id",
                "created_at",
            )[:26]
        )
        return Response(
            {"items": rows[:25], "next_before": rows[24]["id"] if len(rows) > 25 else None}
        )

    def post(self, request):
        proof = bearer_proof(request.auth, "staff.manage")
        data = request.data
        if not isinstance(data, dict):
            return Response({"error": "invalid_request"}, status=400)
        try:
            operation = data.get("operation")
            if operation in ("propose", "emergency") and set(data) == (
                {"operation", "subject", "factor", "ticket"}
                | ({"role"} if operation == "propose" else set())
            ):
                role = StaffRole.RESPONDER
                if operation == "propose":
                    if data["role"] not in StaffRole.values or data["role"] == StaffRole.RESPONDER:
                        raise ParseError()
                    role = StaffRole(data["role"])
                factor = data["factor"]
                if type(factor) is not int or not 0 < factor < 2**63:
                    raise ParseError()
                key = uuid_value(request.headers.get("Idempotency-Key"))
                change = propose(
                    proof,
                    uuid_value(data["subject"]),
                    role,
                    factor,
                    uuid_value(data["ticket"]),
                    key,
                    live_proof,
                )
                return Response(
                    {"request": str(change.pk), "expires_at": change.expires_at},
                    status=201,
                    headers={"Location": request.path + "?request=" + str(change.pk)},
                )
            if operation == "approve" and set(data) == {"operation", "request"}:
                approve(proof, uuid_value(data["request"]), live_proof)
                return Response(status=204)
            if operation == "deprovision" and set(data) == {"operation", "subject", "ticket"}:
                deprovision(
                    proof,
                    uuid_value(data["subject"]),
                    uuid_value(data["ticket"]),
                    uuid_value(request.headers.get("Idempotency-Key")),
                    live_proof,
                )
                return Response(status=204)
        except IdempotencyConflict:
            return Response({"error": "idempotency_conflict"}, status=409)
        except StaffConflict:
            return Response({"error": "staff_change_conflict"}, status=409)
        return Response({"error": "invalid_request"}, status=400)
