"""The queue row is also the serialization point for all of one listener's intent."""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Deferrable, F, Q
from django.utils import timezone


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)

    class Meta:
        abstract = True


class Queue(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
    guest = models.UUIDField(unique=True, null=True)
    expires_at = models.DateTimeField(null=True, db_index=True)
    merged_into = models.ForeignKey("self", null=True, on_delete=models.CASCADE)
    version = models.PositiveBigIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(user__isnull=False, guest=None, expires_at=None, merged_into=None)
                | (
                    Q(user=None, guest__isnull=False, expires_at__isnull=False)
                    & ~Q(pk=F("merged_into_id"))
                ),
                name="library_single_owner",
            ),
            models.CheckConstraint(condition=Q(version__gt=0), name="library_version"),
        ]


class Owned(Record):
    owner = models.ForeignKey(Queue, on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


class Receipt(Owned):
    key = models.UUIDField()
    operation = models.CharField(max_length=32)
    digest = models.CharField(max_length=64)
    version = models.PositiveBigIntegerField()
    resource = models.UUIDField(null=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "operation", "key"], name="library_retry")
        ]


class QueueItem(Owned):
    episode = models.ForeignKey("content.Episode", on_delete=models.CASCADE)
    position = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "episode"], name="queue_episode"),
            models.UniqueConstraint(
                fields=["owner", "position"], name="queue_order", deferrable=Deferrable.DEFERRED
            ),
        ]


class Folder(Owned):
    name = models.CharField(max_length=120)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "id"], name="folder_scope"),
            models.CheckConstraint(condition=~Q(name=""), name="folder_name"),
        ]


class Kind(models.TextChoices):
    MANUAL = "manual"
    SMART = "smart"


class Playlist(Owned):
    folder = models.ForeignKey(Folder, null=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=8, choices=Kind)
    rules = models.JSONField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=~Q(name=""), name="playlist_name"),
            models.CheckConstraint(
                condition=Q(kind=Kind.MANUAL, rules__isnull=True)
                | Q(kind=Kind.SMART, rules__isnull=False),
                name="playlist_mode",
            ),
        ]


class PlaylistItem(Record):
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE)
    episode = models.ForeignKey("content.Episode", on_delete=models.CASCADE)
    position = models.PositiveIntegerField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["playlist", "episode"], name="playlist_episode"),
            models.UniqueConstraint(
                fields=["playlist", "position"],
                name="playlist_order",
                deferrable=Deferrable.DEFERRED,
            ),
        ]


class Follow(Owned):
    show = models.ForeignKey("content.Show", null=True, on_delete=models.CASCADE)
    entity = models.ForeignKey("football.Entity", null=True, on_delete=models.CASCADE)
    newest = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(show__isnull=False, entity=None, newest__lte=20)
                | Q(show=None, entity__isnull=False, newest=0),
                name="library_follow_subject",
            ),
            models.UniqueConstraint(fields=["owner", "show"], name="library_show"),
            models.UniqueConstraint(fields=["owner", "entity"], name="library_football"),
        ]


class Bookmark(Owned):
    episode = models.ForeignKey("content.Episode", on_delete=models.CASCADE)
    position_ms = models.PositiveBigIntegerField()
    note = models.CharField(max_length=500, blank=True)


class Attention(models.TextChoices):
    NEW = "new"
    ARCHIVED = "archived"
    DISMISSED = "dismissed"


class InboxItem(Owned):
    episode = models.ForeignKey("content.Episode", on_delete=models.CASCADE)
    state = models.CharField(max_length=12, choices=Attention, default=Attention.NEW)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "episode"], name="library_inbox"),
            models.CheckConstraint(
                condition=Q(state__in=Attention.values), name="library_attention"
            ),
        ]


class DownloadPolicy(Record):
    owner = models.OneToOneField(Queue, on_delete=models.CASCADE)
    wifi_only = models.BooleanField(default=True)
    data_saver = models.BooleanField(default=True)
    storage_mb = models.PositiveIntegerField(default=512)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(storage_mb__range=(32, 65536)), name="library_storage"
            )
        ]


class DownloadIntent(Owned):
    episode = models.ForeignKey("content.Episode", on_delete=models.CASCADE)
    pinned = models.BooleanField(default=False)
    automatic = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "episode"], name="library_download"),
            models.CheckConstraint(
                condition=Q(pinned=True) | Q(automatic=True), name="library_intent"
            ),
        ]
