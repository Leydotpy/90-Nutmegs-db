"""PostgreSQL owns event custody, per-stream ordering, receipts and operator evidence."""

from uuid import uuid4

from django.db import models
from django.db.models import Q
from django.utils import timezone


class StreamFields(models.Model):
    mailbox = models.CharField(max_length=64)
    producer = models.CharField(max_length=40)
    tenant_id = models.UUIDField(null=True)
    aggregate_type = models.CharField(max_length=32)
    aggregate_id = models.UUIDField()

    class Meta:
        abstract = True


class StreamPosition(StreamFields):
    # For outbox this is the last enqueued sequence. For an inbox it is the last applied.
    sequence = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("mailbox", "producer", "tenant_id", "aggregate_type", "aggregate_id"),
                nulls_distinct=False,
                name="event_stream_scope",
            )
        ]


class EventRecord(StreamFields):
    class State(models.TextChoices):
        PENDING = "pending"
        LEASED = "leased"
        DONE = "done"
        DEAD = "dead"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    event_id = models.UUIDField()
    audience = models.CharField(max_length=40)
    event_type = models.CharField(max_length=64)
    schema_version = models.PositiveIntegerField()
    sequence = models.PositiveBigIntegerField()
    digest = models.CharField(max_length=64)
    frame = models.BinaryField(null=True)
    state = models.CharField(max_length=8, choices=State, default=State.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    lease_token = models.UUIDField(null=True)
    lease_until = models.DateTimeField(null=True)
    reason = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    settled_at = models.DateTimeField(null=True)

    def frame_bytes(self) -> bytes:
        if self.frame is None:
            raise ValueError("Event payload retention has expired")
        return bytes(self.frame)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("mailbox", "event_id"), name="event_mailbox_identity"),
            models.UniqueConstraint(
                fields=(
                    "mailbox",
                    "producer",
                    "tenant_id",
                    "aggregate_type",
                    "aggregate_id",
                    "sequence",
                ),
                nulls_distinct=False,
                name="event_mailbox_sequence",
            ),
            models.CheckConstraint(
                condition=Q(sequence__gt=0, schema_version__gt=0), name="event_positive_version"
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        state="pending",
                        lease_token=None,
                        lease_until=None,
                        settled_at=None,
                        frame__isnull=False,
                    )
                    | Q(
                        state="leased",
                        lease_token__isnull=False,
                        lease_until__isnull=False,
                        settled_at=None,
                        frame__isnull=False,
                    )
                    | Q(
                        state__in=["done", "dead"],
                        lease_token=None,
                        lease_until=None,
                        settled_at__isnull=False,
                    )
                ),
                name="event_record_lifecycle",
            ),
        ]
        indexes = [
            models.Index(fields=("tenant_id", "-created_at"), name="event_ops_scope"),
            models.Index(
                fields=("mailbox", "producer", "audience", "tenant_id", "state", "available_at"),
                name="event_ready",
            ),
            models.Index(
                fields=("lease_until",), condition=Q(state="leased"), name="event_lease_expiry"
            ),
            models.Index(
                fields=("settled_at",),
                condition=Q(state__in=["done", "dead"]),
                name="event_retention",
            ),
        ]


class QuarantinedMessage(models.Model):
    """Unadmitted bytes are never persisted. Only the trusted route is attributed."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    mailbox = models.CharField(max_length=64)
    producer = models.CharField(max_length=40)
    audience = models.CharField(max_length=40)
    tenant_id = models.UUIDField(null=True)
    digest = models.CharField(max_length=64)
    reason = models.CharField(max_length=32)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [models.Index(fields=("tenant_id", "-created_at"), name="quarantine_ops_scope")]
        constraints = [
            models.UniqueConstraint(
                fields=("mailbox", "producer", "audience", "tenant_id", "digest", "reason"),
                nulls_distinct=False,
                name="event_quarantine_once",
            )
        ]


class OperatorAudit(models.Model):
    actor = models.CharField(max_length=63)
    action = models.CharField(max_length=12)
    tenant_id = models.UUIDField(null=True)
    record_id = models.UUIDField(null=True)
    reason = models.CharField(max_length=32)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
