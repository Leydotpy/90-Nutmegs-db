"""Read-only v1 metadata. Project the bounded output of content.selectors only."""

from rest_framework import serializers

from domains.content.models import Season, Show
from domains.content.selectors import Item, Page


class Card(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    slug = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)
    published_at = serializers.DateTimeField(read_only=True)


class ShowCard(Card):
    language = serializers.CharField(read_only=True)
    explicit_content = serializers.BooleanField(read_only=True)
    topic = serializers.CharField(source="topic.slug", read_only=True, default=None)


class SeasonCard(Card):
    show_id = serializers.UUIDField(read_only=True)
    number = serializers.IntegerField(read_only=True, allow_null=True)
    position = serializers.IntegerField(read_only=True)


class EpisodeCard(Card):
    show_id = serializers.UUIDField(read_only=True)
    season_id = serializers.UUIDField(read_only=True, allow_null=True)
    episode_number = serializers.IntegerField(read_only=True, allow_null=True)
    episode_type = serializers.CharField(read_only=True)
    explicit_content = serializers.BooleanField(read_only=True)
    duration_ms = serializers.IntegerField(read_only=True, allow_null=True)
    topic = serializers.CharField(source="topic.slug", read_only=True, default=None)


class ShowDetail(ShowCard):
    subtitle = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    website_url = serializers.URLField(read_only=True)


class SeasonDetail(SeasonCard):
    description = serializers.CharField(read_only=True)


class EpisodeDetail(EpisodeCard):
    subtitle = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    public_available_at = serializers.DateTimeField(read_only=True)


def _project(item: Item, *, detail: bool) -> dict:
    if isinstance(item, Show):
        return (ShowDetail if detail else ShowCard)(item).data
    if isinstance(item, Season):
        return (SeasonDetail if detail else SeasonCard)(item).data
    return (EpisodeDetail if detail else EpisodeCard)(item).data


def document(item: Item) -> dict:
    return _project(item, detail=True)


def collection(page: Page) -> dict:
    return {
        "results": [_project(item, detail=False) for item in page.results],
        "next_cursor": page.next_cursor,
    }
