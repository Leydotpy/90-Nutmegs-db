"""Isolated Listener v1 timed-text profile. All reads use the DJ-12 transcript action."""

from uuid import UUID

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.urls import path
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from domains.transcripts import selectors

from .playback import Boundary

ROOT = "api/v1/episodes/<uuid:episode>/text/"
TIMED = ROOT + "<str:track>/<str:tag>/"
ERRORS = {code: OpenApiTypes.OBJECT for code in (400, 401, 404, 409)}
PAGE = [OpenApiParameter("cursor", str), OpenApiParameter("page_size", int, default=25)]


class Private(Boundary):
    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if isinstance(response.data, dict) and "error" in response.data:
            error = response.data["error"]
            error["message"] = "Transcript request declined."
            if isinstance(exc, ValidationError) and exc.messages in (
                ["invalid_cursor"],
                ["invalid_page_size"],
            ):
                error["code"] = exc.messages[0]
        return response


class Span(serializers.Serializer):
    position = serializers.IntegerField()
    start_ms = serializers.IntegerField()
    end_ms = serializers.IntegerField()


class Segment(Span):
    text = serializers.CharField()
    speaker = serializers.CharField()


class Chapter(Span):
    title = serializers.CharField()
    description = serializers.CharField()


class TextVersion(serializers.Serializer):
    revision = serializers.UUIDField()
    canonical = serializers.UUIDField(allow_null=True)
    language = serializers.CharField()


class TextPage(TextVersion):
    track = serializers.CharField()
    duration_ms = serializers.IntegerField()
    captions = serializers.BooleanField()
    next_cursor = serializers.CharField(allow_null=True)


class SegmentPage(TextPage):
    results = Segment(many=True)


class ChapterPage(TextPage):
    results = Chapter(many=True)


class SummaryText(TextVersion):
    summary = serializers.CharField()


def timed(request, episode: UUID, track: str, tag: str, *, chapters: bool) -> dict:
    params = request.query_params
    allowed = {"cursor", "page_size"}
    if not chapters:
        allowed.add("q")
    if set(params) - allowed or any(len(params.getlist(key)) != 1 for key in params):
        raise ValidationError("Invalid query.")
    size = params.get("page_size", "25")
    if len(size) > 3 or not size.isascii() or not size.isdigit():
        raise ValidationError("invalid_page_size")
    return selectors.page(
        request.auth.viewer,
        episode,
        track,
        tag,
        size=int(size),
        chapters=chapters,
        query=params.get("q", ""),
        cursor=params.get("cursor"),
    )


class Segments(Private):
    @extend_schema(
        parameters=[*PAGE, OpenApiParameter("q", str)],
        responses={200: SegmentPage, **ERRORS},
    )
    def get(self, request, episode: UUID, track: str, tag: str):
        return Response(SegmentPage(timed(request, episode, track, tag, chapters=False)).data)


class Chapters(Private):
    @extend_schema(parameters=PAGE, responses={200: ChapterPage, **ERRORS})
    def get(self, request, episode: UUID, track: str, tag: str):
        return Response(ChapterPage(timed(request, episode, track, tag, chapters=True)).data)


class Summary(Private):
    @extend_schema(responses={200: SummaryText, **ERRORS})
    def get(self, request, episode: UUID, tag: str):
        if request.query_params:
            raise ValidationError("Unexpected query.")
        data = selectors.summary(request.auth.viewer, episode, tag)
        return Response(SummaryText(data).data)


class WebVTT(JSONRenderer):
    media_type = "text/vtt"
    format = "vtt"


class SubRip(JSONRenderer):
    media_type = "application/x-subrip"
    format = "srt"


def export(
    request, episode: UUID, track: str, tag: str, renderer: type[JSONRenderer]
) -> HttpResponse:
    if request.query_params:
        raise ValidationError("Unexpected query.")
    content = selectors.captions(request.auth.viewer, episode, track, tag, renderer.format)
    response = HttpResponse(content, content_type=f"{renderer.media_type}; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="captions.{renderer.format}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Language"] = tag
    return response


class Caption(Private):
    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        response.content_type = "application/json"
        return response


class VTT(Caption):
    renderer_classes = [WebVTT]

    @extend_schema(
        operation_id="episode_webvtt",
        responses={
            (200, "text/vtt"): OpenApiTypes.STR,
            **{(k, "application/json"): v for k, v in ERRORS.items()},
        },
    )
    def get(self, request, episode: UUID, track: str, tag: str):
        return export(request, episode, track, tag, WebVTT)


class SRT(Caption):
    renderer_classes = [SubRip]

    @extend_schema(
        operation_id="episode_subrip",
        responses={
            (200, "application/x-subrip"): OpenApiTypes.STR,
            **{(k, "application/json"): v for k, v in ERRORS.items()},
        },
    )
    def get(self, request, episode: UUID, track: str, tag: str):
        return export(request, episode, track, tag, SubRip)


urlpatterns = [
    path(TIMED + "segments/", Segments.as_view()),
    path(TIMED + "chapters/", Chapters.as_view()),
    path(TIMED + "captions.vtt/", VTT.as_view()),
    path(TIMED + "captions.srt/", SRT.as_view()),
    path(ROOT + "summary/<str:tag>/", Summary.as_view()),
]
