from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Role(models.TextChoices):
    ADMIN = "admin"
    PUBLISHER = "publisher"
    EDITOR = "editor"
    PRODUCER = "producer"
    VIEWER = "viewer"


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


class CreatorProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT
    )
    name = models.CharField(max_length=100)
    bio = models.CharField(max_length=1000, blank=True)
    version = models.PositiveBigIntegerField(default=1)


class Organization(Record):
    name = models.CharField(max_length=120)
    # The non-removable owner is an implicit member. Team roles cannot confer ownership.
    owner = models.ForeignKey(CreatorProfile, on_delete=models.PROTECT)


class Membership(Record):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    profile = models.ForeignKey(CreatorProfile, on_delete=models.PROTECT)
    role = models.CharField(max_length=16, choices=Role)
    version = models.PositiveBigIntegerField(default=1)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("organization", "profile"), name="creator_member"),
            models.CheckConstraint(
                condition=Q(role__in=Role.values, version__gt=0), name="creator_member_role"
            ),
        ]


class Invitation(Record):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    invited_by = models.ForeignKey(CreatorProfile, on_delete=models.PROTECT)
    inviter_version = models.PositiveBigIntegerField()
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=16, choices=Role)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "recipient"),
                condition=Q(accepted_at=None, revoked_at=None),
                name="creator_pending_invite",
            ),
            models.CheckConstraint(
                condition=Q(role__in=Role.values, expires_at__gt=F("created_at"))
                & (
                    Q(accepted_at=None)
                    | Q(
                        accepted_at__gte=F("created_at"),
                        accepted_at__lt=F("expires_at"),
                        revoked_at=None,
                    )
                ),
                name="creator_invitation_window",
            ),
        ]


class Stewardship(models.Model):
    show = models.OneToOneField("content.Show", primary_key=True, on_delete=models.PROTECT)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField(default=1)


class Transfer(Record):
    show = models.ForeignKey(Stewardship, on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField()
    origin = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    destination = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    proposed_by = models.ForeignKey(CreatorProfile, on_delete=models.PROTECT)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("show",),
                condition=Q(accepted_at=None, revoked_at=None),
                name="creator_pending_transfer",
            ),
            models.CheckConstraint(
                condition=~Q(origin=F("destination"))
                & Q(expires_at__gt=F("created_at"))
                & (
                    Q(accepted_at=None)
                    | Q(
                        accepted_at__gte=F("created_at"),
                        accepted_at__lt=F("expires_at"),
                        revoked_at=None,
                    )
                ),
                name="creator_transfer_window",
            ),
        ]


class Network(Record):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=1000, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("organization", "name"), name="creator_network_name")
        ]


class NetworkShow(models.Model):
    network = models.ForeignKey(Network, on_delete=models.PROTECT)
    stewardship = models.ForeignKey(Stewardship, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("network", "stewardship"), name="creator_network_show")
        ]


class Decision(models.TextChoices):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"


class Review(Record):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    stewardship_version = models.PositiveBigIntegerField()
    draft = models.ForeignKey("content.PublicationRevision", on_delete=models.PROTECT)
    registration = models.ForeignKey("media.Registration", null=True, on_delete=models.PROTECT)
    submitted_by = models.ForeignKey(CreatorProfile, on_delete=models.PROTECT)
    decision = models.CharField(max_length=10, choices=Decision, default=Decision.PENDING)
    decided_by = models.ForeignKey(
        CreatorProfile, on_delete=models.PROTECT, null=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True)
    grant_version = models.PositiveBigIntegerField(null=True)
    rights_ticket = models.UUIDField(null=True)
    version = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("draft", "stewardship_version"),
                condition=Q(decision__in=[Decision.PENDING, Decision.APPROVED]),
                name="creator_open_review",
            ),
            models.CheckConstraint(
                condition=Q(decision__in=Decision.values)
                & (
                    ~Q(decision=Decision.APPROVED)
                    | (
                        Q(
                            decided_by__isnull=False,
                            decided_at__isnull=False,
                            grant_version__gt=0,
                            rights_ticket__isnull=False,
                        )
                        & Q(grant_version__isnull=False)
                        & ~Q(decided_by=F("submitted_by"))
                    )
                ),
                name="creator_independent_approval",
            ),
        ]


class CreatorAudit(Record):
    actor_id = models.UUIDField()
    organization_id = models.UUIDField(null=True)
    previous_organization_id = models.UUIDField(null=True)
    action = models.CharField(max_length=40)
    object_id = models.UUIDField()
    version = models.PositiveBigIntegerField()
    correlation_id = models.UUIDField(default=uuid4)
    retry_key = models.UUIDField(null=True)
    fingerprint = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("actor_id", "retry_key"), name="creator_retry")
        ]
        indexes = [models.Index(fields=["organization_id", "-created_at"], name="creator_history")]
