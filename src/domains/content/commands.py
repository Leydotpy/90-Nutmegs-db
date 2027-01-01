"""Commands accept trusted editor resolvers, never ownership or role flags from the wire."""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from .models import EpisodeType, Visibility


class Conflict(Exception):
    """The argument is a stable machine code for the application boundary."""


@dataclass(frozen=True)
class Mandate:
    actor_id: UUID
    appointment_id: UUID
    grant_id: int


type Editor = Callable[[], Mandate]
type Recheck = Callable[[Mandate], None]


@dataclass(frozen=True)
class OrganizationEditor:
    """A scoped resolver supplied only by the creator application layer."""

    tenant: UUID
    show_id: UUID | None
    purpose: str
    resolve: Editor

    def __call__(self) -> Mandate:
        return self.resolve()


@contextmanager
def authorize() -> Iterator[None]:
    try:
        yield
    except PermissionDenied:
        logging.getLogger(__name__).warning(
            "Editorial access denied", extra={"event": "catalogue_denied"}
        )
        raise


@dataclass(frozen=True)
class ShowDraft:
    slug: str
    title: str
    language: str
    subtitle: str = ""
    description: str = ""
    website_url: str = ""
    explicit_content: bool = False
    topic_id: UUID | None = None


@dataclass(frozen=True)
class SeasonDraft:
    show_id: UUID
    slug: str
    title: str
    position: int
    number: int | None = None
    description: str = ""


@dataclass(frozen=True)
class EpisodeDraft:
    show_id: UUID
    slug: str
    title: str
    visibility: Visibility
    season_id: UUID | None = None
    subtitle: str = ""
    description: str = ""
    episode_number: int | None = None
    episode_type: EpisodeType = EpisodeType.FULL
    topic_id: UUID | None = None
    duration_ms: int | None = None
    preview_ms: int = 0
    explicit_content: bool = False
    premium_available_at: datetime | None = None
    public_available_at: datetime | None = None


type Draft = ShowDraft | SeasonDraft | EpisodeDraft


@dataclass(frozen=True)
class Schedule:
    when: datetime
    zone: str

    def instant(self) -> datetime:
        # A wall time must include an offset valid at that instant in its stated IANA zone.
        if timezone.is_naive(self.when):
            raise ValidationError("Supply an explicit UTC offset.")
        try:
            local = self.when.astimezone(UTC).astimezone(ZoneInfo(self.zone))
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValidationError("Unknown time zone.") from exc
        if local.utcoffset() != self.when.utcoffset() or local <= timezone.now():
            raise ValidationError("Invalid local time or schedule in the past.")
        return local.astimezone(UTC)
