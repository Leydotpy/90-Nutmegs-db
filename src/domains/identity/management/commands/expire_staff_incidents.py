from django.core.management.base import BaseCommand

from domains.identity.staff import expire_incidents


class Command(BaseCommand):
    help = "Retire expired emergency appointments after their enforced access deadlines."

    def handle(self, *args, **options):
        self.stdout.write(f"Retired {expire_incidents()} expired incident appointment(s).")
