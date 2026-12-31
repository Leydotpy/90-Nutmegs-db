"""Resolve platform catalogue and media rights together in the command transaction."""

from collections.abc import Callable

from django.core.exceptions import PermissionDenied

from config.catalogue import platform_editor
from domains.content.commands import Editor, Mandate
from domains.identity.models import User
from domains.identity.staff import StaffProof


def media_editor(proof: StaffProof, reload_proof: Callable[[int], StaffProof | None]) -> Editor:
    publish = platform_editor(proof, reload_proof)

    def confirm() -> Mandate:
        actor = publish()
        grant = (
            User.user_permissions.through.objects.select_for_update(of=("self",))
            .filter(
                user_id=actor.actor_id,
                permission__content_type__app_label="media",
                permission__content_type__model="mediaasset",
                permission__codename="manage_media",
            )
            .first()
        )
        if grant is None:
            raise PermissionDenied
        return actor

    return confirm
