from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from config.dependencies import web_dependencies

id_headers = [
    OpenApiParameter(
        name,
        OpenApiTypes.UUID,
        OpenApiParameter.HEADER,
        response=outgoing,
        required=outgoing,
        description="A UUID is assigned when the incoming value is missing or invalid.",
    )
    for name in ("X-Request-ID", "X-Correlation-ID")
    for outgoing in (False, True)
]


class ProbeStatus(serializers.Serializer):
    status = serializers.CharField()


class Probe(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ["get", "head"]

    def result(self, value: str, code: int = 200) -> Response:
        return Response({"status": value}, status=code, headers={"Cache-Control": "no-store"})


class Live(Probe):
    @extend_schema(
        parameters=id_headers, responses={200: ProbeStatus}, description="Process is serving HTTP."
    )
    def get(self, request: Request) -> Response:
        return self.result("live")


class Ready(Probe):
    @extend_schema(
        parameters=id_headers,
        responses={200: ProbeStatus, 503: ProbeStatus},
        description="The migrated identity table and the shared rate-limit cache are available.",
    )
    def get(self, request: Request) -> Response:
        if not all(web_dependencies().values()):
            return self.result("unavailable", 503)
        return self.result("ready")
