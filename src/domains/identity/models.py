import uuid
from typing import ClassVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, router
from django.db.models.functions import Collate, Lower, Trim

from .emails import canonical_email


class UserManager(BaseUserManager["User"]):
    def create_user(self, email: str, password: str | None = None, **extra_fields) -> "User":
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self.db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields) -> "User":
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["is_staff"] is not True or extra_fields["is_superuser"] is not True:
            raise ValueError("A superuser must have is_staff and is_superuser enabled.")
        return self.create_user(email, password, **extra_fields)

    def get_by_natural_key(self, username: str | None) -> "User":
        try:
            key = canonical_email(username, using=self.db)
        except ValidationError as exc:
            raise self.model.DoesNotExist from exc
        return self.get(email=key)

    async def aget_by_natural_key(self, username: str | None) -> "User":
        return await sync_to_async(self.get_by_natural_key)(username)


_DOMAIN_LABEL = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"


class User(AbstractUser):
    username = None  # type: ignore[assignment]
    first_name = None  # type: ignore[assignment]
    last_name = None  # type: ignore[assignment]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.CharField(max_length=254, unique=True, db_collation="C")
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []
    objects: ClassVar[UserManager] = UserManager()  # type: ignore[assignment]

    class Meta:
        permissions = [("manage_account_status", "Can activate and suspend accounts")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    email=models.Func(
                        Lower(Collate(Trim("email"), "pg_c_utf8")), function="NORMALIZE"
                    ),
                    email__regex=rf"^[^@[:space:]]+@{_DOMAIN_LABEL}(\.{_DOMAIN_LABEL})+$",
                ),
                name="identity_email_canonical",
            ),
            # PostgreSQL formats UUIDs with the version and variant at fixed positions.
            models.CheckConstraint(
                condition=models.Q(id__regex=r"^.{14}4.{4}[89ab]"),
                name="identity_uuid_version_four",
            ),
        ]

    def get_full_name(self) -> str:
        return ""

    def get_short_name(self) -> str:
        return ""

    def clean(self) -> None:
        self.email = canonical_email(
            self.email, using=router.db_for_write(type(self), instance=self)
        )

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._saved_id = instance.pk
        return instance

    def save(self, *args, **kwargs) -> None:
        if getattr(self, "_saved_id", self.pk) != self.pk:
            raise ValidationError("The user ID is immutable.")
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)
        self.email = canonical_email(self.email, using=using)
        super().save(*args, **kwargs)
        self._saved_id = self.pk


def validate_time_zone(value: str) -> None:
    try:
        ZoneInfo(value)
    except ValueError, ZoneInfoNotFoundError:
        raise ValidationError("Choose an IANA time zone.", code="invalid") from None


class PendingSignup(models.Model):
    """Only self-service accounts can expire before their first proof of ownership."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True
    )
    display_name = models.CharField(max_length=100, blank=True)
    time_zone = models.CharField(max_length=64, blank=True, validators=[validate_time_zone])


class StatusAction(models.TextChoices):
    ACTIVATE = "activate", "Activate"
    SUSPEND = "suspend", "Suspend"


class AccountStatusChange(models.Model):
    # Pseudonymous snapshots keep the decision attributable through later account erasure.
    actor_id = models.UUIDField()
    subject_id = models.UUIDField()
    action = models.CharField(max_length=8, choices=StatusAction)
    correlation_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        indexes = [models.Index(fields=["subject_id", "-id"], name="identity_status_latest")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(action__in=StatusAction.values), name="identity_status_action"
            ),
        ]


class StaffRole(models.TextChoices):
    SECURITY = "security", "Access custodian"
    AUDIT = "audit", "Audit reader"
    BILLING = "billing", "Billing operator"
    EXPORT = "export", "Export operator"
    MODERATION = "moderation", "Moderation reviewer"
    OPERATIONS = "operations", "Destructive operations reviewer"
    RECOVERY = "recovery", "Emergency custodian"
    RESPONDER = "responder", "Temporary incident responder"


class StaffBootstrap(models.Model):
    """A non-identifying, one-time installation latch independent of audit retention."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)

    class Meta:
        default_permissions = ()
        constraints = [models.CheckConstraint(condition=models.Q(pk=1), name="identity_staff_once")]


class StaffAppointment(models.Model):
    """The reviewed role and factor for one tenure. Django grants can narrow its powers."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=16, choices=StaffRole)
    factor_id = models.PositiveBigIntegerField()
    ticket = models.UUIDField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True)

    class Meta:
        default_permissions = ()
        permissions = [
            ("enter_staff", "Enter the staff service"),
            ("read_staff_audit", "Read platform staff access audit"),
            ("grant_staff", "Propose and approve staff appointments"),
            ("revoke_staff", "End a staff appointment"),
            ("emergency_staff", "Authorize temporary incident response"),
            ("staff_billing", "Pass the platform billing permission check"),
            ("staff_export", "Pass the platform export permission check"),
            ("staff_moderation", "Pass the platform moderation permission check"),
            ("staff_destructive", "Pass the platform destructive-action permission check"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__isnull=True)
                | models.Q(ends_at__gt=models.F("starts_at")),
                name="identity_staff_tenure",
            ),
        ]


class StaffAccessRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requester_id = models.UUIDField()
    requester_appointment = models.UUIDField()
    idempotency_key = models.UUIDField()
    approver_id = models.UUIDField(null=True)
    subject_id = models.UUIDField()
    subject_revision = models.PositiveBigIntegerField()
    role = models.CharField(max_length=16, choices=StaffRole)
    factor_id = models.PositiveBigIntegerField()
    proof_id = models.BigIntegerField()
    ticket = models.UUIDField()
    expires_at = models.DateTimeField()
    approved_at = models.DateTimeField(null=True)

    class Meta:
        default_permissions = ()
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(requester_id=models.F("subject_id")),
                name="identity_staff_distinct_requester",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(approved_at__isnull=True, approver_id__isnull=True)
                    | (
                        models.Q(approved_at__isnull=False, approver_id__isnull=False)
                        & ~models.Q(approver_id=models.F("requester_id"))
                        & ~models.Q(approver_id=models.F("subject_id"))
                    )
                ),
                name="identity_staff_two_approvers",
            ),
            models.UniqueConstraint(
                fields=["requester_id", "idempotency_key"],
                condition=models.Q(role="responder"),
                name="identity_staff_emergency_key",
            ),
            models.UniqueConstraint(
                fields=["requester_id", "idempotency_key"],
                condition=~models.Q(role="responder"),
                name="identity_staff_proposal_key",
            ),
        ]


class StaffAudit(models.Model):
    """Minimal evidence survives revocation, user deletion and factor replacement."""

    actor_id = models.UUIDField(null=True)
    idempotency_key = models.UUIDField(null=True)
    subject_id = models.UUIDField()
    action = models.CharField(max_length=24)
    correlation_id = models.UUIDField(default=uuid.uuid4)
    role = models.CharField(max_length=16, choices=StaffRole, blank=True)
    request_id = models.UUIDField(null=True)
    ticket = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=["actor_id", "idempotency_key"],
                condition=models.Q(action="deprovisioned"),
                name="identity_staff_revocation_key",
            )
        ]
        indexes = [models.Index(fields=["subject_id", "-id"], name="identity_staff_audit_subject")]

    def __str__(self):
        return f"{self.action} {self.subject_id}"
