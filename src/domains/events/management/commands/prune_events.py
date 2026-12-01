import json

from django.core.management.base import BaseCommand

from domains.events.records import prune


class Command(BaseCommand):
    help = "Run a bounded retention batch with the dedicated maintenance database role."

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(prune()))
