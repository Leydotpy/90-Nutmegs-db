"""Isolated Listener contract. Only a trusted server adapter supplies the principal."""

from collections.abc import Callable
from uuid import UUID

from django.core.exceptions import ValidationError
from django.urls import path
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response

from domains.library import collections, intent, ordering, selectors
from domains.library.commands import Command, execute
from domains.library.models import Attention, Kind

from .playback import Boundary, StrictInput, errors, etag, precondition

ROOT = "api/v1/me/"
WRITE = [
    OpenApiParameter("Idempotency-Key", OpenApiTypes.UUID, OpenApiParameter.HEADER, required=True),
    precondition(True),
    etag,
]


class Private(Boundary):
    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if isinstance(response.data, dict) and "error" in response.data:
            error = response.data["error"]
            error["message"] = "Library request declined."
            if isinstance(exc, ValidationError) and exc.messages in (
                ["invalid_cursor"],
                ["invalid_page_size"],
            ):
                error["code"] = exc.messages[0]
        return response


class Revision(serializers.Serializer):
    version = serializers.IntegerField()
    resource = serializers.UUIDField(allow_null=True)


class QueueOrder(StrictInput):
    action = serializers.ChoiceField(choices=ordering.ACTIONS)
    episode = serializers.UUIDField(required=False)
    position = serializers.IntegerField(required=False, min_value=0, max_value=499)
    episodes = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=500)


class PlaylistOrder(QueueOrder):
    playlist = serializers.UUIDField()


class NewFolder(StrictInput):
    name = serializers.CharField(max_length=120)


class SmartRules(StrictInput):
    followed = serializers.BooleanField(required=False)
    played = serializers.BooleanField(required=False)
    completed = serializers.BooleanField(required=False)
    bookmarked = serializers.BooleanField(required=False)
    show = serializers.CharField(required=False, max_length=36)
    within_days = serializers.IntegerField(required=False, min_value=1, max_value=365)
    max_duration_ms = serializers.IntegerField(required=False, min_value=1)
    sort = serializers.ChoiceField(required=False, choices=["oldest", "newest"])


class NewPlaylist(NewFolder):
    kind = serializers.ChoiceField(choices=Kind.choices)
    folder = serializers.UUIDField(required=False)
    rules = SmartRules(required=False)


class FilePlaylist(StrictInput):
    playlist = serializers.UUIDField()
    folder = serializers.UUIDField(allow_null=True)


class ReviseRules(StrictInput):
    playlist = serializers.UUIDField()
    rules = SmartRules()


class Transfer(StrictInput):
    source_playlist = serializers.UUIDField()
    target_playlist = serializers.UUIDField()
    episode = serializers.UUIDField()
    position = serializers.IntegerField(min_value=0, max_value=499)


class DeleteCollection(StrictInput):
    collection = serializers.ChoiceField(choices=["playlist", "folder"])
    target = serializers.UUIDField()


class ShowPreferences(StrictInput):
    newest = serializers.IntegerField(min_value=0, max_value=20, default=0)


class EntityFollow(StrictInput):
    entity = serializers.UUIDField()
    kind = serializers.CharField(max_length=16)
    following = serializers.BooleanField()


class SaveBookmark(StrictInput):
    episode = serializers.UUIDField()
    position_ms = serializers.IntegerField(min_value=0)
    note = serializers.CharField(allow_blank=True, max_length=500, required=False)


class DeleteBookmark(StrictInput):
    bookmark = serializers.UUIDField()


class InboxDecision(StrictInput):
    episodes = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=100)
    state = serializers.ChoiceField(choices=Attention.choices)


class Pin(StrictInput):
    episode = serializers.UUIDField()
    pinned = serializers.BooleanField()


class Preferences(StrictInput):
    wifi_only = serializers.BooleanField()
    data_saver = serializers.BooleanField()
    storage_mb = serializers.IntegerField(min_value=32, max_value=65536)


class OrderedItem(serializers.Serializer):
    episode_id = serializers.UUIDField(allow_null=True)
    position = serializers.IntegerField(required=False)


class FolderRow(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class PlaylistRow(FolderRow):
    folder_id = serializers.UUIDField(allow_null=True)
    kind = serializers.ChoiceField(choices=Kind.choices)
    rules = SmartRules(allow_null=True)


class FollowRow(serializers.Serializer):
    show_id = serializers.UUIDField(allow_null=True)
    entity_id = serializers.UUIDField(allow_null=True)
    entity_kind = serializers.CharField(allow_null=True)
    newest = serializers.IntegerField()


class BookmarkRow(serializers.Serializer):
    id = serializers.UUIDField()
    episode_id = serializers.UUIDField()
    position_ms = serializers.IntegerField()
    note = serializers.CharField()


class InboxRow(serializers.Serializer):
    episode_id = serializers.UUIDField()
    state = serializers.ChoiceField(choices=Attention.choices)


class DownloadRow(serializers.Serializer):
    episode_id = serializers.UUIDField()
    pinned = serializers.BooleanField()
    automatic = serializers.BooleanField()


def mutate(request, command: Command, location: str | None = None) -> Response:
    if request.query_params:
        raise ValidationError("Unexpected query.")
    key = serializers.UUIDField().run_validation(request.headers.get("Idempotency-Key"))
    result = execute(request.auth, command, key=key, expected=request.headers.get("If-Match"))
    response = Response(Revision(result).data, status=201 if location else 200)
    response["ETag"] = result.validator
    if location:
        response["Location"] = f"/{ROOT}{location}/{result.resource}/"
    return response


def action(
    route: str,
    body: type[StrictInput],
    command: Callable[..., Command],
    location: str | None = None,
):
    class Execute(Private):
        @extend_schema(
            operation_id="library_" + route.replace("/", "_").replace("-", "_"),
            request=body,
            parameters=WRITE,
            responses={201 if location else 200: Revision, **errors},
        )
        def post(self, request):
            payload = body(data=request.data)
            payload.is_valid(raise_exception=True)
            data = dict(payload.validated_data)
            if "episodes" in data:
                data["episodes"] = tuple(data["episodes"])
            return mutate(request, command(**data), location)

    return path(f"{ROOT}{route}/", Execute.as_view())


class ShowFollow(Private):
    @extend_schema(request=ShowPreferences, parameters=WRITE, responses={200: Revision, **errors})
    def put(self, request, show: UUID):
        body = ShowPreferences(data=request.data)
        body.is_valid(raise_exception=True)
        return mutate(request, intent.FollowShow(show, True, **body.validated_data))

    @extend_schema(request=None, parameters=WRITE, responses={200: Revision, **errors})
    def delete(self, request, show: UUID):
        if request.data:
            raise ValidationError("Unexpected body.")
        return mutate(request, intent.FollowShow(show, False))


class DownloadPreferences(Private):
    @extend_schema(parameters=[etag], responses={200: Preferences, **errors})
    def get(self, request):
        if request.query_params:
            raise ValidationError("Unexpected query.")
        values, validator = selectors.policy(request.auth)
        return Response(values, headers={"ETag": validator})


def listing(collection: str, serializer: type[serializers.Serializer]):
    parameters = [
        etag,
        OpenApiParameter("cursor", str),
        OpenApiParameter("page_size", int, default=25),
    ]
    options = {"playlists": "folder", "items": "playlist", "inbox": "state"}
    extra = options.get(collection)
    if extra:
        parameters.append(
            OpenApiParameter(
                extra, str if extra == "state" else OpenApiTypes.UUID, required=extra == "playlist"
            )
        )
    output = inline_serializer(
        name=collection.title() + "Page",
        fields={
            "results": serializer(many=True),
            "next_cursor": serializers.CharField(allow_null=True),
        },
    )

    class Listing(Private):
        @extend_schema(
            operation_id="library_list_" + collection,
            parameters=parameters,
            responses={
                200: output,
                **{k: v for k, v in errors.items() if k in (400, 401, 404, 409)},
            },
        )
        def get(self, request):
            params = request.query_params
            if set(params) - {"cursor", "page_size", extra} or any(
                len(params.getlist(k)) != 1 for k in params
            ):
                raise ValidationError("Invalid query.")
            size = params.get("page_size", "25")
            if not size.isascii() or not size.isdigit() or len(size) > 3:
                raise ValidationError("invalid_page_size")
            filters = {}
            if extra and extra in params:
                filters[extra] = (
                    params[extra]
                    if extra == "state"
                    else serializers.UUIDField().run_validation(params[extra])
                )
            page = selectors.page(
                request.auth, collection, size=int(size), cursor=params.get("cursor"), **filters
            )
            return Response(
                {
                    "results": serializer(page.results, many=True).data,
                    "next_cursor": page.next_cursor,
                },
                headers={"ETag": page.validator},
            )

    return path(f"{ROOT}{collection}/", Listing.as_view())


def detail(collection: str, serializer: type[serializers.Serializer]):
    class Detail(Private):
        @extend_schema(
            operation_id="library_read_" + collection,
            parameters=[etag],
            responses={
                200: serializer,
                **{k: v for k, v in errors.items() if k in (400, 401, 404)},
            },
        )
        def get(self, request, resource: UUID):
            if request.query_params:
                raise ValidationError("Unexpected query.")
            result = selectors.page(request.auth, collection, resource=resource)
            return Response(serializer(result.results[0]).data, headers={"ETag": result.validator})

    return path(f"{ROOT}{collection}/<uuid:resource>/", Detail.as_view())


urlpatterns = [
    detail("folders", FolderRow),
    detail("playlists", PlaylistRow),
    detail("bookmarks", BookmarkRow),
    listing("queue", OrderedItem),
    listing("folders", FolderRow),
    listing("playlists", PlaylistRow),
    listing("items", OrderedItem),
    listing("follows", FollowRow),
    listing("bookmarks", BookmarkRow),
    listing("inbox", InboxRow),
    listing("downloads", DownloadRow),
    path(ROOT + "follows/shows/<uuid:show>/", ShowFollow.as_view()),
    path(ROOT + "download-preferences/", DownloadPreferences.as_view()),
    action("queue/commands", QueueOrder, ordering.Order),
    action("playlists/commands", PlaylistOrder, ordering.Order),
    action("folders/create", NewFolder, collections.CreateFolder, "folders"),
    action("playlists/create", NewPlaylist, collections.CreatePlaylist, "playlists"),
    action("playlists/file", FilePlaylist, collections.FilePlaylist),
    action("playlists/rules", ReviseRules, collections.ReviseRules),
    action("playlists/transfer", Transfer, collections.Transfer),
    action("collections/delete", DeleteCollection, collections.DeleteCollection),
    action("follows/entities", EntityFollow, intent.FollowEntity),
    action("bookmarks/create", SaveBookmark, intent.SaveBookmark, "bookmarks"),
    action("bookmarks/remove", DeleteBookmark, intent.DeleteBookmark),
    action("inbox/decide", InboxDecision, intent.MarkInbox),
    action("downloads/pin", Pin, intent.Pin),
    action("download-preferences/set", Preferences, intent.Preferences),
]
