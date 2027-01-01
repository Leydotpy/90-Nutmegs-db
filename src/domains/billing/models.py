"""Minimal billing history. A refund or chargeback is a linked negative entry."""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from domains.commerce.models import CODE, EXPONENTS


class Kind(models.TextChoices):
    TRIAL = "trial"
    PAID = "paid"
    FAILED = "failed"
    CANCEL_AT_END = "cancel_at_end"
    RESUME = "resume"
    CANCEL = "cancel"
    EXPIRE = "expire"
    REFUND = "refund"
    CHARGEBACK = "chargeback"


class State(models.TextChoices):
    RECEIVED = "received"
    HELD = "held"
    APPLIED = "applied"
    DUPLICATE = "duplicate"


class Reason(models.TextChoices):
    UNAVAILABLE = "unavailable"
    MISMATCH = "mismatch"
    SEQUENCE = "sequence"
    TRANSITION = "transition"


class CheckoutIntent(models.Model):
    """The provider must bind its customer to this opaque, single-intent alias."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    price = models.ForeignKey("commerce.Price", on_delete=models.PROTECT)
    provider = models.CharField(max_length=48)
    merchant = models.UUIDField()
    customer = models.UUIDField(default=uuid4, unique=True)
    key = models.UUIDField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "key"], name="billing_checkout_key"),
            models.CheckConstraint(condition=Q(provider__regex=CODE), name="billing_provider"),
        ]


class ProviderBillingEvent(models.Model):
    """Verified delivery identity and processing outcome. Never persist the body."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    checkout = models.ForeignKey(CheckoutIntent, on_delete=models.PROTECT)
    provider = models.CharField(max_length=48)
    external_event_id = models.UUIDField()
    event_type = models.CharField(max_length=16, choices=Kind)
    payload_hash = models.CharField(max_length=64)
    received_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=12, choices=State, default=State.RECEIVED)
    attempt_count = models.PositiveIntegerField(default=0)
    last_error = models.CharField(max_length=16, choices=Reason, blank=True)
    recovered = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["checkout", "status", "received_at"], name="billing_recovery")
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "external_event_id"], name="billing_event_once"
            ),
            models.CheckConstraint(
                condition=Q(event_type__in=Kind.values, payload_hash__regex="^[0-9a-f]{64}$")
                & (
                    Q(status=State.RECEIVED, processed_at=None, attempt_count=0, last_error="")
                    | Q(
                        status=State.HELD,
                        processed_at=None,
                        attempt_count__gt=0,
                        last_error__in=Reason.values,
                    )
                    | Q(
                        status__in=[State.APPLIED, State.DUPLICATE],
                        processed_at__isnull=False,
                        attempt_count__gt=0,
                        last_error="",
                    )
                ),
                name="billing_outcome",
            ),
        ]


class LedgerEntry(models.Model):
    """One immutable effect per upstream operation, even across distinct delivery IDs."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    checkout = models.ForeignKey(CheckoutIntent, on_delete=models.PROTECT)
    event = models.OneToOneField(ProviderBillingEvent, on_delete=models.PROTECT)
    provider = models.CharField(max_length=48)
    agreement = models.UUIDField()
    operation = models.UUIDField()
    sequence = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=16, choices=Kind)
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    original = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "operation"], name="billing_effect_once"),
            models.UniqueConstraint(fields=["checkout", "sequence"], name="billing_next_effect"),
            models.UniqueConstraint(
                fields=["provider", "agreement", "sequence"], name="billing_agreement"
            ),
            models.CheckConstraint(
                condition=Q(sequence__gt=0, currency__in=list(EXPONENTS), kind__in=Kind.values)
                & (
                    Q(kind=Kind.PAID, amount_minor__gt=0, original=None)
                    | Q(
                        kind__in=[Kind.REFUND, Kind.CHARGEBACK],
                        amount_minor__lt=0,
                        original__isnull=False,
                    )
                    | (
                        ~Q(kind__in=[Kind.PAID, Kind.REFUND, Kind.CHARGEBACK])
                        & Q(amount_minor=0, original=None)
                    )
                ),
                name="billing_effect_kind",
            ),
        ]


class Reconciliation(models.Model):
    """An operator requested an authoritative read. Only the provider can settle."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    event = models.ForeignKey(ProviderBillingEvent, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(default=timezone.now)
