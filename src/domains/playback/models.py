"""Playback owns resume positions. A session is a temporary lease on one position."""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class State(models.TextChoices):
    PLAYING = "playing"
    PAUSED = "paused"
    STOPPED = "stopped"
    ENDED = "ended"


OPEN = (State.PLAYING, State.PAUSED)
MAX_MS = 2**53 - 1


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)

    class Meta:
        abstract = True


class ListenerHistory(Record):
    """Lock before a mutation. A consumed guest history keeps only a short-lived receipt."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
    guest = models.UUIDField(unique=True, null=True)
    expires_at = models.DateTimeField(null=True)
    merged_into = models.ForeignKey("self", null=True, on_delete=models.CASCADE)
    revision = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(user__isnull=False, guest=None, expires_at=None, merged_into=None)
                | (
                    Q(user=None, guest__isnull=False, expires_at__isnull=False)
                    & ~Q(pk=F("merged_into_id"))
                ),
                name="playback_single_owner",
            )
        ]


class PlaybackDevice(Record):
    history = models.ForeignKey(ListenerHistory, on_delete=models.CASCADE)
    installation = models.UUIDField()
    created_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["history", "installation"], name="playback_installation"
            )
        ]


class PlaybackProgress(Record):
    history = models.ForeignKey(ListenerHistory, on_delete=models.CASCADE)
    episode = models.ForeignKey("content.Episode", on_delete=models.CASCADE)
    tenant = models.UUIDField(null=True)
    generation = models.PositiveBigIntegerField(null=True)
    episode_version = models.PositiveBigIntegerField()
    programme = models.UUIDField(null=True)
    epoch = models.UUIDField(null=True)
    mapping_revision = models.PositiveBigIntegerField(null=True)
    offset_ms = models.PositiveBigIntegerField(default=0)
    duration_ms = models.PositiveBigIntegerField()
    position_ms = models.PositiveBigIntegerField(default=0)
    started_at = models.DateTimeField(default=timezone.now)
    last_played_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True)
    play_count = models.PositiveIntegerField(default=1)
    version = models.PositiveBigIntegerField(default=1)

    class Meta:
        indexes = [
            models.Index(
                fields=["history", "-last_played_at", "-id"],
                condition=Q(programme=None, completed_at=None, position_ms__gt=0),
                name="playback_continue",
            )
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["history", "episode", "programme"],
                nulls_distinct=False,
                name="playback_one_position",
            ),
            models.CheckConstraint(
                condition=Q(
                    duration_ms__gt=0,
                    duration_ms__lte=MAX_MS,
                    position_ms__lte=F("duration_ms"),
                    version__gt=0,
                    play_count__gt=0,
                    episode_version__gt=0,
                )
                & (Q(completed_at=None) | Q(position_ms__gte=(F("duration_ms") * 95 + 99) / 100)),
                name="playback_position_bounds",
            ),
            models.CheckConstraint(
                condition=Q(programme=None, epoch=None, mapping_revision=None, offset_ms=0)
                | Q(
                    programme__isnull=False,
                    epoch__isnull=False,
                    mapping_revision__isnull=False,
                    mapping_revision__gt=0,
                    offset_ms__lte=MAX_MS - F("duration_ms"),
                ),
                name="playback_timeline",
            ),
        ]


class ListeningSession(Record):
    history = models.ForeignKey(ListenerHistory, on_delete=models.CASCADE)
    device = models.ForeignKey(PlaybackDevice, on_delete=models.CASCADE)
    progress = models.ForeignKey(PlaybackProgress, on_delete=models.CASCADE)
    key = models.UUIDField()
    request_hash = models.CharField(max_length=64)
    last_hash = models.CharField(max_length=64, blank=True)
    state = models.CharField(max_length=8, choices=State, default=State.PLAYING)
    rate_milli = models.PositiveSmallIntegerField()
    sequence = models.PositiveBigIntegerField(default=0)
    version = models.PositiveBigIntegerField(default=1)
    started_at = models.DateTimeField(default=timezone.now)
    last_active_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["history", "key"], name="playback_start_key"),
            models.UniqueConstraint(
                fields=["history"], condition=Q(state__in=OPEN), name="playback_one_active"
            ),
            models.CheckConstraint(
                condition=Q(
                    state__in=State.values,
                    version__gt=0,
                    rate_milli__range=(500, 3000),
                    expires_at__gt=F("last_active_at"),
                ),
                name="playback_session_bounds",
            ),
        ]


class PlaybackPreference(Record):
    history = models.ForeignKey(ListenerHistory, on_delete=models.CASCADE)
    show = models.ForeignKey("content.Show", null=True, on_delete=models.CASCADE)
    rate_milli = models.PositiveSmallIntegerField()
    rewind_seconds = models.PositiveSmallIntegerField(default=15)
    forward_seconds = models.PositiveSmallIntegerField(default=30)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["history", "show"], nulls_distinct=False, name="playback_preference"
            ),
            models.CheckConstraint(
                condition=Q(
                    rate_milli__range=(500, 3000),
                    rewind_seconds__range=(5, 120),
                    forward_seconds__range=(5, 120),
                ),
                name="playback_speed_bounds",
            ),
        ]
