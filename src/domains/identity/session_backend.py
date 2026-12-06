"""Keep Django's signed database sessions and index their server-held account references."""

from uuid import UUID

from asgiref.sync import sync_to_async
from django.contrib.auth import HASH_SESSION_KEY, SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore as DatabaseSessions
from django.db import transaction

from .models import SessionOwner, User


def subject_proofs(data):
    pairs = [(data.get(SESSION_KEY), data.get(HASH_SESSION_KEY))]
    pairs.extend(
        (value[0], value[2])
        for key, value in data.items()
        if key.startswith("identity_proof_")
        and isinstance(value, (list, tuple))
        and len(value) == 3
    )
    staged = data.get("account_login")
    if isinstance(staged, dict):
        pairs.append((staged.get("user_pk"), None))
    proofs = []
    for value, digest in pairs:
        if isinstance(value, str) and (digest is None or isinstance(digest, str)):
            try:
                proofs.append((UUID(value), digest))
            except ValueError:
                continue
    return proofs


class SessionStore(DatabaseSessions):
    @transaction.atomic
    def save(self, must_create=False):
        proofs = subject_proofs(self)
        subjects = {uid for uid, _ in proofs}
        if subjects:
            owners = {
                user.pk: user
                for user in User.objects.select_for_update(no_key=True)
                .filter(pk__in=subjects)
                .order_by("pk")
            }
            for uid, digest in proofs:
                owner = owners.get(uid)
                if (
                    not owner
                    or not owner.is_active
                    or (
                        digest
                        and owner.session_generation
                        and not digest.endswith(f":{owner.session_generation}")
                    )
                ):
                    # Django verifies the full password-derived hash on read. Discard a late revoked write.
                    self.clear()
                    super().save(must_create=must_create)
                    return
        super().save(must_create=must_create)
        if subjects and self.session_key:
            SessionOwner.objects.bulk_create(
                [SessionOwner(session_id=self.session_key, subject_id=uid) for uid in subjects],
                ignore_conflicts=True,
            )

    async def asave(self, must_create=False):
        await sync_to_async(self.save)(must_create=must_create)
