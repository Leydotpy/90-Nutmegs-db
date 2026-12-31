"""One scheduler tick. Run with a dedicated Django database role and no user input."""

import os

import django
from django.core.exceptions import PermissionDenied


def run() -> tuple[int, int]:
    from config.catalogue import recheck_publication
    from domains.content.commands import Conflict
    from domains.content.services import due, release_due

    published = held = 0
    for target in due():
        try:
            if release_due(target, recheck_publication):
                published += 1
        except (Conflict, PermissionDenied):
            # Retain the schedule for authorized cancellation and a new editorial decision.
            held += 1
    return published, held


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
    django.setup()
    published, held = run()
    print(f"Published {published}, held for editorial review {held}")
    raise SystemExit(1 if held else 0)
