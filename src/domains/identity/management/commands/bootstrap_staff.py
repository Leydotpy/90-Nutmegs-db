from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from domains.identity.staff import StaffConflict, bootstrap_custodians


class Command(BaseCommand):
    help = "Initialize two distinct verified staff custodians in the offline installation ceremony."

    def add_arguments(self, parser):
        parser.add_argument(
            "--custodian",
            nargs=2,
            action="append",
            required=True,
            metavar=("USER_UUID", "FACTOR_ID"),
        )
        parser.add_argument("--ticket", type=UUID, required=True)

    def handle(self, *args, **options):
        try:
            first, second = [(UUID(uid), int(factor)) for uid, factor in options["custodian"]]
            bootstrap_custodians(first, second, options["ticket"])
        except (StaffConflict, PermissionDenied, ValueError) as exc:
            raise CommandError(
                "Staff bootstrap was denied. Check the ceremony and installation state."
            ) from exc
        self.stdout.write("Installed the two reviewed staff appointments.")
