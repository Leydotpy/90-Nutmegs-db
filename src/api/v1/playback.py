"""Listener v1 contract. This URLconf stays isolated until the BFF adapter qualifies."""

import re
from dataclasses import asdict
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import path
from drf_spectacular.extensions import OpenApiAuthenticationExtension, OpenApiSerializerExtension
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException, NotAuthenticated
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from config.telemetry import request_id
from domains.content.commands import Conflict
from domains.playback import sessions
from domains.playback.authority import Player, integer
from domains.playback.history import continuing
from domains.playback.models import MAX_MS, State
from domains.playback.sessions import Event, Snapshot, Version


class PlayerAuthentication(BaseAuthentication):
    def authenticate(self, request):
        # Set only by a trusted server resource adapter. Never read headers or browser sessions.
        player = getattr(request._request, "playback_principal", None)
        if not isinstance(player, Player):
            raise NotAuthenticated
        return None, player

    def authenticate_header(self, request):
        return "Bearer"


class PlayerScheme(OpenApiAuthenticationExtension):
    target_class = PlayerAuthentication
    name = "listener"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "description": "Requires a verified Listener or BFF guest binding at the server boundary.",
        }


class PlayerOnly(BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.auth, Player)


class StrictInput(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - self.fields.keys():
            raise serializers.ValidationError({"non_field_errors": ["Unexpected input."]})
        for key in data:
            field = self.fields[key]
            if isinstance(field, serializers.IntegerField) and type(data[key]) is not int:
                raise serializers.ValidationError({key: ["Expected integer."]})
            if isinstance(field, serializers.BooleanField) and type(data[key]) is not bool:
                raise serializers.ValidationError({key: ["Expected boolean."]})
        return super().to_internal_value(data)


class Start(StrictInput):
    episode = serializers.UUIDField()
    programme = serializers.UUIDField(required=False)
    rate_milli = serializers.IntegerField(min_value=500, max_value=3000, required=False)
    restart = serializers.BooleanField(default=False)


class Checkpoint(StrictInput):
    sequence = serializers.IntegerField(min_value=1, max_value=MAX_MS)
    event = serializers.ChoiceField(choices=[kind.value for kind in Event])
    position_ms = serializers.IntegerField(min_value=0, max_value=MAX_MS)


class StrictSchema(OpenApiSerializerExtension):
    """PATCH replaces one checkpoint. The three fields form an indivisible command."""

    target_class = StrictInput
    match_subclasses = True

    def map_serializer(self, auto_schema, direction):
        schema = auto_schema._map_serializer(self.target, direction, bypass_extensions=True)
        schema["additionalProperties"] = False
        if isinstance(self.target, Checkpoint):
            schema["required"] = sorted(self.target.fields)
        return schema


class PlaybackState(serializers.Serializer):
    session = serializers.UUIDField()
    device = serializers.UUIDField()
    episode = serializers.UUIDField()
    state = serializers.ChoiceField(choices=State.choices)
    sequence = serializers.IntegerField()
    version = serializers.IntegerField()
    position_ms = serializers.IntegerField()
    duration_ms = serializers.IntegerField()
    rate_milli = serializers.IntegerField()
    expires_at = serializers.DateTimeField()
    programme = serializers.UUIDField(allow_null=True)
    epoch = serializers.UUIDField(allow_null=True)
    mapping_revision = serializers.IntegerField(allow_null=True)
    programme_ms = serializers.IntegerField(allow_null=True)


class DeviceSummary(serializers.Serializer):
    id = serializers.UUIDField()
    current = serializers.BooleanField()
    registered_at = serializers.DateTimeField()
    last_active_at = serializers.DateTimeField(allow_null=True)


class ResumeItem(serializers.Serializer):
    episode = serializers.UUIDField()
    position_ms = serializers.IntegerField()
    duration_ms = serializers.IntegerField()
    last_played_at = serializers.DateTimeField()


class ResumePage(serializers.Serializer):
    results = ResumeItem(many=True)
    next_cursor = serializers.CharField(allow_null=True)


def version(value: str | None) -> Version:
    if value is None:
        raise Conflict("precondition_required")
    match = re.fullmatch(r'"([a-f0-9-]{36})\.([1-9][0-9]{0,15})"', value)
    if match:
        try:
            session = UUID(match[1])
            if str(session) == match[1]:
                return Version(session, int(match[2]))
        except ValueError:
            pass
    raise Conflict("stale_version")


def legacy_checkpoint(
    player: Player, episode: UUID, expected: Version, sequence: int, seconds: int
) -> Snapshot:
    """DJ-23 compatibility seam for a seconds-only partial update."""
    integer(seconds, 0, MAX_MS // 1000)
    return sessions.checkpoint(player, episode, expected, sequence, Event.HEARTBEAT, seconds * 1000)


def result(value: Snapshot, status: int = 200) -> Response:
    response = Response(PlaybackState(asdict(value)).data, status=status)
    response["ETag"] = f'"{value.session}.{value.version}"'
    return response


class Boundary(APIView):
    authentication_classes = [PlayerAuthentication]
    permission_classes = [PlayerOnly]
    parser_classes = [JSONParser]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response

    def handle_exception(self, exc):
        if isinstance(exc, Conflict):
            code = str(exc)
            status = {
                "precondition_required": 428,
                "stale_version": 412,
                "checkpoint_too_soon": 429,
            }.get(code, 409)
        elif isinstance(exc, PermissionDenied):
            status, code = 404, "unavailable"
        elif isinstance(exc, ValidationError):
            status, code = 400, "invalid_request"
        elif isinstance(exc, APIException):
            status, code = (
                exc.status_code,
                "authentication_required" if exc.status_code == 401 else "invalid_request",
            )
        else:
            return super().handle_exception(exc)
        response = Response(
            {
                "error": {"code": code, "message": "Playback request declined.", "details": {}},
                "request_id": request_id.get() or str(uuid4()),
            },
            status=status,
        )
        if status == 401:
            response["WWW-Authenticate"] = "Bearer"
        if status == 429:
            response["Retry-After"] = str(int(sessions.HEARTBEAT.total_seconds()))
        return response


def precondition(required: bool) -> OpenApiParameter:
    return OpenApiParameter("If-Match", str, OpenApiParameter.HEADER, required=required)


etag = OpenApiParameter("ETag", str, OpenApiParameter.HEADER, response=True)
errors = {status: OpenApiTypes.OBJECT for status in (400, 401, 404, 409, 412, 428)}


class Create(Boundary):
    @extend_schema(
        request=Start,
        parameters=[
            OpenApiParameter(
                "Idempotency-Key", OpenApiTypes.UUID, OpenApiParameter.HEADER, required=True
            ),
            precondition(False),
            etag,
        ],
        responses={201: PlaybackState, **errors},
    )
    def post(self, request):
        body = Start(data=request.data)
        body.is_valid(raise_exception=True)
        key = serializers.UUIDField().run_validation(request.headers.get("Idempotency-Key"))
        previous = request.headers.get("If-Match")
        value = sessions.start(
            request.auth,
            key=key,
            previous=version(previous) if previous is not None else None,
            **body.validated_data,
        )
        response = result(value, 201)
        response["Location"] = "/api/v1/me/listening-sessions/active/"
        return response


class Current(Boundary):
    @extend_schema(
        parameters=[etag],
        responses={
            200: PlaybackState,
            204: None,
            401: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
            409: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request):
        value = sessions.active(request.auth)
        return result(value) if value else Response(status=204)


class Progress(Boundary):
    @extend_schema(
        request=Checkpoint,
        parameters=[precondition(True), etag],
        responses={200: PlaybackState, 429: OpenApiTypes.OBJECT, **errors},
    )
    def patch(self, request, episode_id: UUID):
        expected = version(request.headers.get("If-Match"))
        body = Checkpoint(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        return result(
            sessions.checkpoint(
                request.auth,
                episode_id,
                expected,
                data["sequence"],
                Event(data["event"]),
                data["position_ms"],
            )
        )


class ContinueListening(Boundary):
    @extend_schema(
        parameters=[OpenApiParameter("cursor", str), OpenApiParameter("limit", int)],
        responses={
            200: ResumePage,
            400: OpenApiTypes.OBJECT,
            401: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
            409: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request):
        params = request.query_params
        if set(params) - {"limit", "cursor"} or any(len(params.getlist(k)) != 1 for k in params):
            raise ValidationError("Invalid query.")
        limit = serializers.IntegerField(min_value=1, max_value=10).run_validation(
            params.get("limit", "5")
        )
        page = continuing(request.auth, cursor=params.get("cursor"), limit=limit)
        return Response(ResumePage(page).data)


class Devices(Boundary):
    @extend_schema(
        responses={
            200: DeviceSummary(many=True),
            401: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
        }
    )
    def get(self, request):
        return Response(DeviceSummary(sessions.devices(request.auth), many=True).data)


class Revoke(Boundary):
    @extend_schema(responses={204: None, 401: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT})
    def delete(self, request, device_id: UUID):
        sessions.revoke(request.auth, device_id)
        return Response(status=204)


urlpatterns = [
    path("api/v1/me/listening-sessions/", Create.as_view()),
    path("api/v1/me/listening-sessions/active/", Current.as_view()),
    path("api/v1/me/progress/<uuid:episode_id>/", Progress.as_view()),
    path("api/v1/me/continue-listening/", ContinueListening.as_view()),
    path("api/v1/me/playback-devices/", Devices.as_view()),
    path("api/v1/me/playback-devices/<uuid:device_id>/", Revoke.as_view()),
]
