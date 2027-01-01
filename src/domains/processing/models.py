"""One workflow per command, one job per derivative, one lease per attempt."""

from uuid import uuid4

from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from integrations.registry import MAX_ATTEMPTS

from .profiles import PROFILES


class State(models.TextChoices):
    QUEUED = "QUEUED"
    DISPATCHED = "DISPATCHED"
    ACCEPTED = "ACCEPTED"
    RUNNING = "RUNNING"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    CANCELLED = "CANCELLED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


ACTIVE = (State.DISPATCHED, State.ACCEPTED, State.RUNNING, State.CANCEL_REQUESTED)
TERMINAL = (State.SUCCEEDED, State.FAILED, State.CANCELLED, State.EXPIRED)


class Workflow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant_id = models.UUIDField()
    source = models.ForeignKey("media.AssetVersion", on_delete=models.PROTECT)
    target_version = models.PositiveBigIntegerField()
    actor_id = models.UUIDField()
    retry_key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)
    deadline = models.DateTimeField()
    check_at = models.DateTimeField(null=True, db_index=True)
    withdrawn_at = models.DateTimeField(null=True)
    cancelled_at = models.DateTimeField(null=True)
    cancelled_by = models.UUIDField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("tenant_id", "actor_id", "retry_key"), name="processing_request_key"
            ),
            models.CheckConstraint(
                condition=Q(deadline__gt=F("created_at")), name="processing_budget"
            ),
            models.CheckConstraint(
                condition=Q(cancelled_at=None, cancelled_by=None)
                | Q(cancelled_at__isnull=False, cancelled_by__isnull=False),
                name="processing_cancel_actor",
            ),
        ]


class ProcessingJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    workflow = models.ForeignKey(Workflow, related_name="jobs", on_delete=models.PROTECT)
    operation = models.PositiveSmallIntegerField()
    profile = models.PositiveSmallIntegerField(default=1)
    optional = models.BooleanField()
    position = models.PositiveSmallIntegerField()
    requires = models.ManyToManyField("self", symmetrical=False, related_name="dependants")
    state = models.CharField(max_length=20, choices=State, default=State.QUEUED)
    sequence = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    reason = models.CharField(max_length=32, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workflow", "position"), name="processing_step_position"
            ),
            models.UniqueConstraint(
                fields=("workflow", "operation"), name="processing_step_operation"
            ),
            models.CheckConstraint(
                condition=Q(operation__in=tuple(PROFILES), profile=1, state__in=State.values),
                name="processing_job_profile",
            ),
        ]


class ProcessingAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    job = models.ForeignKey(ProcessingJob, related_name="attempts", on_delete=models.PROTECT)
    number = models.PositiveSmallIntegerField()
    submitted_id = models.UUIDField(unique=True, default=uuid4)
    submitted_at = models.DateTimeField(db_index=True)
    expires_at = models.DateTimeField()
    cancel_id = models.UUIDField(null=True, unique=True)
    destination = models.OneToOneField(
        "media.AssetVersion", null=True, on_delete=models.PROTECT, related_name="+"
    )
    state = models.CharField(max_length=20, choices=State, default=State.DISPATCHED)
    finished_at = models.DateTimeField(null=True)
    reason = models.CharField(max_length=32, blank=True)
    result_id = models.UUIDField(null=True, unique=True)
    build_id = models.UUIDField(null=True)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("job", "number"), name="processing_lease_number"),
            models.CheckConstraint(
                condition=Q(number__range=(1, MAX_ATTEMPTS), expires_at__gt=F("submitted_at")),
                name="processing_lease_window",
            ),
            models.CheckConstraint(
                condition=Q(state__in=ACTIVE, finished_at=None)
                | Q(state__in=TERMINAL, finished_at__isnull=False),
                name="processing_lease_state",
            ),
            models.CheckConstraint(
                condition=~Q(state=State.SUCCEEDED)
                | Q(destination__isnull=False, result_id__isnull=False, build_id__isnull=False),
                name="processing_success_evidence",
            ),
            models.UniqueConstraint(
                fields=("job",), condition=Q(state__in=ACTIVE), name="processing_one_active"
            ),
            models.UniqueConstraint(
                fields=("job",),
                condition=Q(state=State.SUCCEEDED),
                name="processing_one_success",
            ),
        ]
