from django.core.management.base import BaseCommand
from django.utils import timezone

from domains.identity.account_state import RESERVATION_AGE, expire_reservation
from domains.identity.models import PendingSignup


class Command(BaseCommand):
    help = "Release expired self-service registrations. Prints only the number removed."

    def handle(self, *args, **options):
        candidates = PendingSignup.objects.filter(
            created_at__lte=timezone.now() - RESERVATION_AGE
        ).values_list("user_id", flat=True)
        removed = sum(expire_reservation(pk) for pk in candidates.iterator(chunk_size=200))
        self.stdout.write(str(removed))
