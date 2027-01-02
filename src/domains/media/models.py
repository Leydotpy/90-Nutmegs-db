from datetime import timedelta
from uuid import uuid4

from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Kind(models.TextChoices):
    AUDIO = "audio"
    VIDEO = "video"
    IMAGE = "image"
    DOCUMENT = "document"


class Access(models.TextChoices):
    PUBLIC = "public"
    UNLISTED = "unlisted"
    PRIVATE = "private"
    PREMIUM = "premium"
    EARLY = "early"
    AD_FREE = "ad_free"
    MEMBERS = "members"


class Product(models.TextChoices):
    OBJECT = "object"
    IMAGE = "image"
    VIDEO = "video"


class Role(models.TextChoices):
    MASTER = "master"
    RENDITION = "rendition"
    PREVIEW = "preview"
    ARTWORK = "artwork"
    CAPTION = "caption"
    TRANSCRIPT = "transcript"
    WAVEFORM = "waveform"


class State(models.TextChoices):
    PENDING = "pending"
    ISSUING = "issuing"
    UNKNOWN = "unknown"
    ISSUED = "issued"
    READY = "ready"
    QUARANTINED = "quarantined"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"
    DELETING = "deleting"
    DELETED = "deleted"


SHA = "^[a-f0-9]{64}$"


class MediaAsset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant_id = models.UUIDField()
    show = models.ForeignKey("content.Show", on_delete=models.PROTECT, related_name="assets")
    episode = models.ForeignKey(
        "content.Episode", on_delete=models.PROTECT, related_name="assets", null=True
    )
    kind = models.CharField(max_length=12, choices=Kind)
    access = models.CharField(max_length=12, choices=Access)
    source = models.ForeignKey(
        "AssetVersion", null=True, on_delete=models.PROTECT, related_name="derivatives"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        permissions = [("manage_media", "Manage platform media revisions")]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=Kind.values, access__in=Access.values),
                name="media_classification",
            )
        ]
        indexes = [models.Index(fields=["tenant_id", "show", "episode"], name="media_scope")]


class AssetVersion(models.Model):
    """Lifecycle of one immutable input. Publication belongs to the catalogue."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    asset = models.ForeignKey(MediaAsset, related_name="versions", on_delete=models.PROTECT)
    revision = models.PositiveIntegerField()
    state = models.CharField(max_length=16, choices=State, default=State.PENDING)
    created_at = models.DateTimeField(default=timezone.now)
    changed_at = models.DateTimeField(default=timezone.now)
    hold = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("asset", "revision"), name="media_asset_revision"),
            models.CheckConstraint(
                condition=Q(revision__gt=0, state__in=State.values), name="media_version_state"
            ),
        ]
        indexes = [models.Index(fields=["state", "changed_at"], name="media_reconcile")]


class StorageLocation(models.Model):
    """Object UUID is the DJ-04 reference. Restrict provider metadata to this boundary."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    version = models.OneToOneField(AssetVersion, on_delete=models.PROTECT, related_name="location")
    product = models.CharField(max_length=12, choices=Product)
    resource = models.CharField(max_length=300, null=True)
    namespace = models.SlugField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("namespace", "product", "resource"), name="media_resource_id"
            ),
            models.CheckConstraint(
                condition=Q(product__in=Product.values) & ~Q(resource="") & ~Q(namespace=""),
                name="media_storage_identity",
            ),
        ]


class UploadIntent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    version = models.OneToOneField(AssetVersion, on_delete=models.PROTECT, related_name="intent")
    actor_id = models.UUIDField()
    target_version = models.PositiveBigIntegerField()
    retry_key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    role = models.CharField(max_length=16, choices=Role)
    content_type = models.CharField(max_length=80)
    expected_bytes = models.PositiveBigIntegerField()
    expected_sha256 = models.CharField(max_length=64, validators=[RegexValidator(SHA)])
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("actor_id", "retry_key"), name="media_upload_retry"),
            models.CheckConstraint(
                condition=Q(
                    role__in=Role.values,
                    expected_bytes__gt=0,
                    expected_sha256__regex=SHA,
                    target_version__gt=0,
                    expires_at__gt=models.F("created_at"),
                    expires_at__lte=models.F("created_at") + timedelta(minutes=5),
                ),
                name="media_upload_bounds",
            ),
        ]
        indexes = [models.Index(fields=["expires_at"], name="media_expiry")]


class Registration(models.Model):
    """Attested bytes and immutable provider generation. The intent is never evidence."""

    version = models.OneToOneField(
        AssetVersion, on_delete=models.PROTECT, related_name="registration", primary_key=True
    )
    evidence_id = models.UUIDField(unique=True)
    generation = models.CharField(max_length=128)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField()
    detected_type = models.CharField(max_length=80)
    verified_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(sha256__regex=SHA, size__gt=0)
                & ~Q(generation="")
                & ~Q(detected_type=""),
                name="media_verified_bytes",
            )
        ]


class MediaVariant(models.Model):
    """Presentation metadata describes the registered representation of this revision."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    registration = models.OneToOneField(
        Registration, related_name="variant", on_delete=models.PROTECT
    )
    role = models.CharField(max_length=16, choices=Role)
    container = models.CharField(max_length=24)
    codec = models.CharField(max_length=32, blank=True)
    bitrate_kbps = models.PositiveIntegerField(null=True)
    sample_rate_hz = models.PositiveIntegerField(null=True)
    duration_ms = models.PositiveBigIntegerField(null=True)
    width = models.PositiveIntegerField(null=True)
    height = models.PositiveIntegerField(null=True)
    language = models.CharField(max_length=32, blank=True)
    profile = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=Role.values) & ~Q(container="") & ~Q(profile=""),
                name="media_variant_kind",
            )
        ]


class MediaAudit(models.Model):
    version = models.ForeignKey(AssetVersion, on_delete=models.PROTECT, related_name="history")
    actor_id = models.UUIDField(null=True)
    correlation_id = models.UUIDField(default=uuid4)
    action = models.CharField(max_length=32)
    state = models.CharField(max_length=16, choices=State)
    occurred_at = models.DateTimeField(default=timezone.now)


class Notification(models.Model):
    """Durable request to inspect storage. No raw callback or credentials."""

    version = models.ForeignKey(AssetVersion, on_delete=models.PROTECT, related_name="notices")
    digest = models.CharField(max_length=64, unique=True)
    received_at = models.DateTimeField(default=timezone.now)
    handled_at = models.DateTimeField(null=True)


class Removal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    version = models.OneToOneField(AssetVersion, on_delete=models.PROTECT, related_name="removal")
    not_before = models.DateTimeField()
    confirmed_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["confirmed_at", "not_before"], name="media_cleanup")]
