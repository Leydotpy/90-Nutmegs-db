"""A podcast is a Show. Child shows never double as seasons."""

from uuid import uuid4

from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class State(models.TextChoices):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Ownership(models.TextChoices):
    UNASSIGNED = "unassigned"
    PLATFORM = "platform"
    ORGANIZATION = "organization"


class Visibility(models.TextChoices):
    PUBLIC = "public"
    MEMBERS = "members"
    PLAN = "plan"
    ENTITLEMENT = "entitlement"


class EditorialTopic(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    slug = models.SlugField(max_length=128, unique=True)
    title = models.CharField(max_length=150)


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    slug = models.SlugField(max_length=128, unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(max_length=10000, blank=True)
    version = models.PositiveBigIntegerField(default=1)
    status = models.CharField(max_length=12, choices=State, default=State.DRAFT)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    scheduled_zone = models.CharField(max_length=64, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(version__gt=0, slug__regex="^[a-z0-9]+(-[a-z0-9]+)*$") & ~Q(title=""),
                name="%(class)s_identity",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status=State.SCHEDULED,
                        scheduled_for__isnull=False,
                        published_at__isnull=True,
                    )
                    & ~Q(scheduled_zone="")
                )
                | (
                    Q(scheduled_for__isnull=True, scheduled_zone="")
                    & (
                        Q(status__in=[State.DRAFT, State.ARCHIVED], published_at__isnull=True)
                        | Q(status=State.PUBLISHED, published_at__isnull=False)
                    )
                ),
                name="%(class)s_lifecycle",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "scheduled_for", "id"], name="%(class)s_due"),
        ]


class Show(Entry):
    ownership = models.CharField(max_length=16, choices=Ownership, default=Ownership.UNASSIGNED)
    subtitle = models.CharField(max_length=250, blank=True)
    language = models.CharField(max_length=35)
    website_url = models.URLField(blank=True)
    explicit_content = models.BooleanField(default=False)
    topic = models.ForeignKey(EditorialTopic, on_delete=models.PROTECT, null=True, blank=True)

    class Meta(Entry.Meta):
        permissions = [("publish_catalogue", "Manage platform editorial publications")]
        constraints = Entry.Meta.constraints + [
            models.CheckConstraint(
                condition=Q(ownership=Ownership.PLATFORM)
                | Q(
                    ownership__in=[Ownership.UNASSIGNED, Ownership.ORGANIZATION], status=State.DRAFT
                ),
                name="show_steward",
            )
        ]
        indexes = Entry.Meta.indexes + [
            models.Index(fields=["status", "-published_at", "-id"], name="show_feed")
        ]


class Season(Entry):
    slug = models.SlugField(max_length=128)
    show = models.ForeignKey(Show, on_delete=models.PROTECT)
    number = models.PositiveIntegerField(null=True, blank=True)
    position = models.PositiveIntegerField()

    class Meta(Entry.Meta):
        constraints = Entry.Meta.constraints + [
            models.UniqueConstraint(fields=["show", "id"], name="season_show_id"),
            models.UniqueConstraint(fields=["show", "number"], name="season_number"),
            models.UniqueConstraint(fields=["show", "position"], name="season_position"),
            models.UniqueConstraint(fields=["show", "slug"], name="season_slug"),
            models.CheckConstraint(
                condition=Q(position__gt=0) & (Q(number__isnull=True) | Q(number__gt=0)),
                name="season_ordinals",
            ),
        ]
        indexes = Entry.Meta.indexes + [
            models.Index(fields=["show", "status", "-published_at", "-id"], name="season_feed")
        ]


class EpisodeType(models.TextChoices):
    FULL = "full"
    BONUS = "bonus"
    TRAILER = "trailer"


class Episode(Entry):
    show = models.ForeignKey(Show, on_delete=models.PROTECT)
    season = models.ForeignKey(Season, on_delete=models.PROTECT, null=True, blank=True)
    topic = models.ForeignKey(EditorialTopic, on_delete=models.PROTECT, null=True, blank=True)
    subtitle = models.CharField(max_length=250, blank=True)
    episode_number = models.PositiveIntegerField(null=True, blank=True)
    episode_type = models.CharField(max_length=12, choices=EpisodeType, default=EpisodeType.FULL)
    explicit_content = models.BooleanField(default=False)
    duration_ms = models.PositiveBigIntegerField(null=True, blank=True)
    preview_ms = models.PositiveBigIntegerField(default=0)
    visibility = models.CharField(max_length=16, choices=Visibility)
    premium_available_at = models.DateTimeField(null=True, blank=True)
    public_available_at = models.DateTimeField(null=True, blank=True)

    class Meta(Entry.Meta):
        constraints = Entry.Meta.constraints + [
            models.CheckConstraint(
                condition=Q(episode_type__in=EpisodeType.values)
                & (
                    Q(preview_ms=0) | Q(duration_ms__isnull=False, preview_ms__lte=F("duration_ms"))
                ),
                name="episode_preview",
            ),
            models.CheckConstraint(
                condition=(
                    Q(visibility=Visibility.PUBLIC)
                    & (Q(status=State.DRAFT) | Q(public_available_at__isnull=False))
                    & (
                        Q(premium_available_at__isnull=True)
                        | Q(public_available_at__isnull=True)
                        | Q(premium_available_at__lt=F("public_available_at"))
                    )
                )
                | (
                    Q(
                        visibility__in=[
                            Visibility.MEMBERS,
                            Visibility.PLAN,
                            Visibility.ENTITLEMENT,
                        ],
                        public_available_at__isnull=True,
                    )
                    & (Q(status=State.DRAFT) | Q(premium_available_at__isnull=False))
                ),
                name="episode_windows",
            ),
        ]
        indexes = Entry.Meta.indexes + [
            models.Index(
                fields=["show", "status", "visibility", "-published_at", "-id"],
                name="episode_feed",
            ),
        ]


class PublicationRevision(models.Model):
    """Immutable version and the digest of its editorial fields."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    kind = models.CharField(max_length=12)
    object_id = models.UUIDField()
    show_id = models.UUIDField()
    version = models.PositiveBigIntegerField()
    status = models.CharField(max_length=12, choices=State)
    digest = models.CharField(max_length=64)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "object_id", "version"], name="catalogue_revision"
            )
        ]


class PublicationAudit(models.Model):
    revision = models.OneToOneField(PublicationRevision, primary_key=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=16)
    correlation_id = models.UUIDField()
    actor_id = models.UUIDField()
    appointment_id = models.UUIDField()
    grant_id = models.PositiveBigIntegerField()
    rights_ticket = models.UUIDField(null=True)
    retry_key = models.UUIDField(null=True)
    request_digest = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["actor_id", "retry_key"], name="catalogue_retry")
        ]


class PublicationIntent(models.Model):
    """Local transactional outbox for visibility changes. No unregistered wire delivery."""

    event_id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    revision = models.OneToOneField(PublicationRevision, on_delete=models.PROTECT)
