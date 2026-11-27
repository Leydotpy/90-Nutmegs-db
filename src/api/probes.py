from django.db import DatabaseError
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from domains.identity.models import User


class ProbeStatus(serializers.Serializer):
    status = serializers.CharField()


class Probe(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ["get", "head"]

    def result(self, value: str, code: int = 200) -> Response:
        return Response({"status": value}, status=code, headers={"Cache-Control": "no-store"})


class Live(Probe):
    @extend_schema(responses={200: ProbeStatus}, description="Process is serving HTTP.")
    def get(self, request: Request) -> Response:
        return self.result("live")


class Ready(Probe):
    @extend_schema(
        responses={200: ProbeStatus, 503: ProbeStatus},
        description="The migrated identity table is readable.",
    )
    def get(self, request: Request) -> Response:
        try:
            User.objects.exists()
        except DatabaseError:
            return self.result("unavailable", 503)
        return self.result("ready")
