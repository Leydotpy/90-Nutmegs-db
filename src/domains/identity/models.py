import uuid
from typing import ClassVar

from asgiref.sync import sync_to_async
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
