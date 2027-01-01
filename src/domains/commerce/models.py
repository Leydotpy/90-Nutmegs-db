"""Commercial records. Membership and access are derived, never mirrored onto identity."""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Action(models.TextChoices):
    METADATA = "view_metadata"
    PREVIEW = "preview"
    STREAM = "stream"
    EARLY = "early_access"
    DOWNLOAD = "download"
    TRANSCRIPT = "view_transcript"
    CLIP = "clip"
    COMMENT = "comment"
    RSS = "private_rss"
    VIDEO = "view_video"
    AD_FREE = "ad_free"
    LIVE = "programme"
    PARTICIPATE = "participate"
    SPONSOR = "companion_sponsor"


# Explicit product allowlist. Adding a currency needs a reviewed minor-unit exponent.
EXPONENTS = {
    "NGN": 2,
    "USD": 2,
    "GBP": 2,
    "EUR": 2,
    "GHS": 2,
    "KES": 2,
    "ZAR": 2,
    "JPY": 0,
    "KWD": 3,
}
CODE = "^[a-z][a-z0-9_]{0,47}$"


class Interval(models.TextChoices):
    MONTH = "month"
    YEAR = "year"


class Status(models.TextChoices):
    PENDING = "pending"
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    PAUSED = "paused"
    CANCELED = "canceled"
    EXPIRED = "expired"


class Source(models.TextChoices):
    ADMIN = "admin"
    GIFT = "gift"
    PROMOTION = "promotion"
    PURCHASE = "purchase"
    MIGRATION = "migration"


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


class Plan(Record):
    organization = models.ForeignKey("creators.Organization", null=True, on_delete=models.PROTECT)
    code = models.CharField(max_length=48, unique=True)
    name = models.CharField(max_length=100)
    # An explicit upgrade qualifies for this product, subject to its own scoped benefits.
    includes = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    retired_at = models.DateTimeField(null=True)

    class Meta:
        permissions = [("manage_commerce", "Manage platform commercial products and grants")]
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=CODE) & ~Q(name="") & ~Q(pk=F("includes_id")),
                name="commerce_plan_identity",
            )
        ]


class PlanBenefit(Record):
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="benefits")
    action = models.CharField(max_length=24, choices=Action)
    show = models.ForeignKey("content.Show", null=True, on_delete=models.PROTECT)
    network = models.ForeignKey("creators.Network", null=True, on_delete=models.PROTECT)
    stewardship_version = models.PositiveBigIntegerField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(action__in=Action.values)
                & (
                    Q(show__isnull=False, network__isnull=True)
                    | Q(show__isnull=True, network__isnull=False, stewardship_version__isnull=True)
                ),
                name="commerce_single_scope",
            ),
            models.UniqueConstraint(
                fields=["plan", "action", "show", "network"],
                nulls_distinct=False,
                name="commerce_distinct_benefit",
            ),
        ]


class Price(Record):
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="prices")
    code = models.CharField(max_length=48, unique=True)
    currency = models.CharField(max_length=3)
    amount_minor = models.PositiveBigIntegerField()
    interval = models.CharField(max_length=5, choices=Interval)
    retired_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    code__regex=CODE, currency__in=list(EXPONENTS), interval__in=Interval.values
                ),
                name="commerce_price_terms",
            )
        ]


class EpisodePlanRule(models.Model):
    episode = models.OneToOneField("content.Episode", primary_key=True, on_delete=models.PROTECT)
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    draft_version = models.PositiveBigIntegerField()
    stewardship_version = models.PositiveBigIntegerField(null=True)


class Subscription(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    price = models.ForeignKey(Price, on_delete=models.PROTECT)
    source_id = models.UUIDField(unique=True)
    version = models.PositiveBigIntegerField()
    status = models.CharField(max_length=12, choices=Status)
    start = models.DateTimeField()
    end = models.DateTimeField()
    grace_until = models.DateTimeField(null=True)
    cancel_at_end = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["user", "status", "end"], name="commerce_membership")]
        constraints = [
            models.CheckConstraint(
                condition=Q(version__gt=0, status__in=Status.values, start__lt=F("end"))
                & (Q(grace_until=None) | Q(status=Status.PAST_DUE, grace_until__gt=F("end")))
                & (Q(cancel_at_end=False) | Q(status__in=[Status.TRIALING, Status.ACTIVE])),
                name="commerce_period",
            ),
        ]


class EntitlementGrant(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    episode = models.ForeignKey("content.Episode", on_delete=models.PROTECT)
    stewardship_version = models.PositiveBigIntegerField(null=True)
    action = models.CharField(max_length=24, choices=Action)
    source = models.CharField(max_length=12, choices=Source)
    source_id = models.UUIDField()
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    revoked_reason = models.CharField(max_length=48, blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["user", "episode", "action", "valid_until"], name="commerce_direct"
            )
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "source_id", "user", "episode", "action"],
                name="commerce_grant_source",
            ),
            models.CheckConstraint(
                condition=Q(
                    action__in=Action.values,
                    source__in=Source.values,
                    valid_from__lt=F("valid_until"),
                )
                & (
                    Q(revoked_at=None, revoked_reason="")
                    | Q(revoked_at__isnull=False, revoked_reason__regex=CODE)
                ),
                name="commerce_grant_terms",
            ),
        ]


class CommerceAudit(Record):
    """A keyed receipt and immutable period history. No provider payloads or credentials."""

    actor_id = models.UUIDField()
    organization_id = models.UUIDField(null=True)
    operation = models.CharField(max_length=32)
    object_id = models.UUIDField()
    version = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=48)
    correlation_id = models.UUIDField()
    key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    start = models.DateTimeField(null=True)
    end = models.DateTimeField(null=True)
    grace_until = models.DateTimeField(null=True)
    cancel_at_end = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor_id", "key"], name="commerce_receipt")]
        indexes = [models.Index(fields=["object_id", "version"], name="commerce_history")]
