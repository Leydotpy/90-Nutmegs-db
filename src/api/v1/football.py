"""Read-only v1 football projections. Only serialize results of the public selectors."""

from rest_framework import serializers

from domains.football.models import Entity, Kind
from domains.football.selectors import Page


class Card(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    kind = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class RegionalCard(Card):
    region_id = serializers.UUIDField(read_only=True)


class CompetitionCard(Card):
    region_id = serializers.UUIDField(read_only=True, allow_null=True)
    country_id = serializers.UUIDField(read_only=True, allow_null=True)


class SeasonCard(Card):
    competition_id = serializers.UUIDField(read_only=True)
    starts_on = serializers.DateField(read_only=True)
    ends_on = serializers.DateField(read_only=True)


class TeamCard(Card):
    country_id = serializers.UUIDField(read_only=True)
    side = serializers.CharField(read_only=True)
    league_id = serializers.UUIDField(read_only=True, allow_null=True)


class PersonCard(Card):
    country_id = serializers.UUIDField(read_only=True, allow_null=True)


class FixtureCard(Card):
    season_id = serializers.UUIDField(read_only=True, allow_null=True)
    home_id = serializers.UUIDField(read_only=True, allow_null=True)
    away_id = serializers.UUIDField(read_only=True, allow_null=True)
    kickoff = serializers.DateTimeField(read_only=True)
    status = serializers.CharField(read_only=True)


class EventCard(Card):
    fixture_id = serializers.UUIDField(read_only=True)
    team_id = serializers.UUIDField(read_only=True, allow_null=True)
    person_id = serializers.UUIDField(read_only=True, allow_null=True)
    event_kind = serializers.CharField(read_only=True)
    minute = serializers.IntegerField(read_only=True)


CARDS: dict[str, type[Card]] = {
    Kind.REGION: Card,
    Kind.COUNTRY: RegionalCard,
    Kind.COMPETITION: CompetitionCard,
    Kind.SEASON: SeasonCard,
    Kind.TEAM: TeamCard,
    Kind.PERSON: PersonCard,
    Kind.FIXTURE: FixtureCard,
    Kind.EVENT: EventCard,
}


def document(item: Entity) -> dict:
    return CARDS[item.kind](item).data


def collection(page: Page) -> dict:
    return {
        "results": [document(item) for item in page.results],
        "next_cursor": page.next_cursor,
    }
