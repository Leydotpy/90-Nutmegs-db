"""Replacement for allauth.mfa.recovery_codes.internal.auth under ADR 0009."""

from __future__ import annotations

from string import digits
from uuid import uuid4

from allauth.mfa import app_settings
from allauth.mfa.models import Authenticator
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils.crypto import get_random_string

FORMAT = "django-verifiers-v1"


def pending_set() -> dict:
    return {"format": FORMAT, "verifiers": None, "generation": uuid4().hex}


class RecoveryCodes:
    def __init__(self, instance: Authenticator) -> None:
        self.instance = instance

    @classmethod
    def activate(cls, user: AbstractBaseUser) -> RecoveryCodes:
        instance, _ = Authenticator.objects.get_or_create(
            user_id=user.pk,
            type=Authenticator.Type.RECOVERY_CODES,
            defaults={"data": pending_set()},
        )
        return cls(instance)

    def reset(self, prepared: dict | None = None) -> None:
        # The generating flow holds the owner lock. Updating the same authenticator
        # also serializes rotation with a first display or redemption of the old set.
        self.instance.data = pending_set() if prepared is None else prepared
        self.instance.last_used_at = None
        self.instance.save(update_fields=["data", "last_used_at"])

    def _locked_instance(self) -> Authenticator | None:
        row = (
            Authenticator.objects.select_for_update()
            .filter(
                pk=self.instance.pk,
                user_id=self.instance.user_id,
                type=Authenticator.Type.RECOVERY_CODES,
            )
            .first()
        )
        if row is not None:
            self.instance = row
        return row

    @property
    def _verifiers(self) -> list[str | None]:
        data = self.instance.data
        if (
            isinstance(data, dict)
            and data.get("format") == FORMAT
            and isinstance(data.get("verifiers"), list)
        ):
            return data["verifiers"]
        return []

    @property
    def total_count(self) -> int:
        return len(self._verifiers)

    @property
    def unused_count(self) -> int:
        return sum(encoded is not None for encoded in self._verifiers)

    @staticmethod
    def prepare_set() -> tuple[list[str], dict]:
        count = app_settings.RECOVERY_CODE_COUNT
        width = len(str(count - 1))
        secret_digits = app_settings.RECOVERY_CODE_DIGITS - width
        if count < 1 or secret_digits < 20:
            raise ImproperlyConfigured(
                "Recovery codes require at least 20 random decimal digits per slot."
            )
        # A public slot selects one salted verifier. Full codes stay in this response only.
        codes = [
            f"{slot:0{width}d}{get_random_string(secret_digits, digits)}" for slot in range(count)
        ]
        return codes, {"format": FORMAT, "verifiers": [make_password(code) for code in codes]}

    def reveal_once(self) -> list[str]:
        pending = self.instance.data
        if not (
            isinstance(pending, dict)
            and pending.get("format") == FORMAT
            and "verifiers" in pending
            and pending["verifiers"] is None
            and pending.keys() <= {"format", "verifiers", "generation"}
        ):
            return []
        codes, prepared = self.prepare_set()
        # A concurrent viewer or rotation may have won while the hashes were computed.
        with transaction.atomic():
            row = self._locked_instance()
            if row is None or row.data != pending:
                return []
            row.data = prepared
            row.save(update_fields=["data"])
        return codes

    def validate_code(self, code: str) -> bool:
        if len(code) < 21 or not code.isascii() or not code.isdecimal():
            return False
        snapshot = self._verifiers
        if not snapshot:
            return False
        width = len(str(len(snapshot) - 1))
        slot = int(code[:width])
        if slot >= len(snapshot):
            return False
        encoded = snapshot[slot]
        if not isinstance(encoded, str) or not check_password(code, encoded):
            return False
        # Compare the verified salted value again under lock. Another redemption
        # clears this slot and rotation replaces its salt, even for the same slot.
        with transaction.atomic():
            row = self._locked_instance()
            current = self._verifiers
            if row is None or slot >= len(current) or current[slot] != encoded:
                return False
            current[slot] = None
            row.save(update_fields=["data"])
        return True
