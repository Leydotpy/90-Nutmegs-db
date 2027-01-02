"""Private editorial revisions bound to verified media and DJ-10 job evidence."""

from uuid import uuid4

from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Track(models.TextChoices):
    TRANSCRIPT = "transcript"
    TRANSLATION = "translation"
    SUMMARY = "summary"


class Status(models.TextChoices):
    DRAFT = "draft"
    PUBLISHED = "published"
    RETIRED = "retired"
    STALE = "stale"
    ERASED = "erased"


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


class Edition(Record):
    """Serialization point for an episode's editorial decisions and result races."""

    episode = models.OneToOneField("content.Episode", on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField(default=0)


class SourceBound(Record):
    edition = models.ForeignKey(Edition, on_delete=models.PROTECT)
    source = models.ForeignKey("media.AssetVersion", related_name="+", on_delete=models.PROTECT)
    episode_version = models.PositiveBigIntegerField()
    tenant = models.UUIDField(null=True)
    generation = models.PositiveBigIntegerField(null=True)
    track = models.CharField(max_length=12, choices=Track)
    language = models.CharField(max_length=35)
    canonical = models.ForeignKey("Revision", null=True, related_name="+", on_delete=models.PROTECT)

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(episode_version__gt=0)
                & ~Q(language="")
                & (
                    Q(tenant=None, generation=None)
                    | Q(tenant__isnull=False, generation__isnull=False, generation__gt=0)
                )
                & (
                    Q(track=Track.TRANSCRIPT, canonical=None)
                    | Q(track__in=[Track.TRANSLATION, Track.SUMMARY], canonical__isnull=False)
                ),
                name="text_%(class)s_source",
            )
        ]


class TextRequest(SourceBound):
    """Application context, never a second job, attempt or delivery state machine."""

    job = models.OneToOneField("processing.ProcessingJob", on_delete=models.PROTECT)
    expected = models.PositiveBigIntegerField()
    provider = models.CharField(max_length=64)
    model = models.CharField(max_length=96)
    prompt = models.CharField(max_length=64)
    max_cost_micros = models.PositiveBigIntegerField()
    build = models.UUIDField()
    invalidated_at = models.DateTimeField(null=True)


class Revision(SourceBound):
    number = models.PositiveBigIntegerField()
    duration_ms = models.PositiveBigIntegerField()
    status = models.CharField(max_length=10, choices=Status, default=Status.DRAFT)
    author = models.UUIDField()
    reviewer = models.UUIDField(null=True)
    reviewed_at = models.DateTimeField(null=True)
    previous = models.ForeignKey("self", null=True, related_name="+", on_delete=models.PROTECT)
    attempt = models.OneToOneField(
        "processing.ProcessingAttempt", null=True, on_delete=models.PROTECT
    )
    cost_micros = models.PositiveBigIntegerField(null=True)
    captions = models.BooleanField(default=False)
    summary = models.TextField(blank=True)
    erased_at = models.DateTimeField(null=True)

    class Meta(SourceBound.Meta):
        constraints = SourceBound.Meta.constraints + [
            models.UniqueConstraint(fields=("edition", "number"), name="text_revision"),
            models.UniqueConstraint(
                fields=("edition",),
                condition=Q(status=Status.PUBLISHED, track=Track.TRANSCRIPT),
                name="text_one_canonical",
            ),
            models.UniqueConstraint(
                fields=("edition", "track", "language"),
                condition=Q(status=Status.PUBLISHED),
                name="text_public_language",
            ),
            models.CheckConstraint(
                condition=Q(status__in=Status.values, duration_ms__gt=0, number__gt=0)
                & (
                    Q(status=Status.ERASED, erased_at__isnull=False, summary="")
                    | (~Q(status=Status.ERASED) & Q(erased_at=None))
                )
                & (
                    Q(reviewer=None, reviewed_at=None)
                    | (
                        Q(reviewer__isnull=False, reviewed_at__isnull=False)
                        & ~Q(author=F("reviewer"))
                    )
                )
                & (~Q(status=Status.PUBLISHED) | Q(reviewer__isnull=False))
                & (
                    Q(attempt=None, cost_micros=None)
                    | Q(attempt__isnull=False, cost_micros__isnull=False)
                ),
                name="text_revision_bounds",
            ),
        ]


class Span(models.Model):
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    position = models.PositiveIntegerField()
    start_ms = models.PositiveBigIntegerField()
    end_ms = models.PositiveBigIntegerField()

    class Meta:
        abstract = True
        constraints = [
            models.UniqueConstraint(fields=("revision", "position"), name="text_%(class)s_order"),
            models.CheckConstraint(
                condition=Q(end_ms__gt=F("start_ms")), name="text_%(class)s_span"
            ),
        ]


class Segment(Span):
    speaker = models.CharField(max_length=100, blank=True)
    text = models.TextField()


class Chapter(Span):
    title = models.CharField(max_length=160)
    description = models.CharField(max_length=1000, blank=True)
