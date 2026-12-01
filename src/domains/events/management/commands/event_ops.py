import json
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from domains.events.records import outside_transaction


class Command(BaseCommand):
    help = "Inspect or replay events using the authenticated PostgreSQL operator login."
    requires_system_checks: list[str] = []

    def add_arguments(self, parser):
        parser.add_argument("operation", choices=("inspect", "replay"))
        parser.add_argument(
            "--tenant", required=True, help="A tenant UUID, or global for identity events."
        )
        parser.add_argument("--record", type=UUID)
        parser.add_argument(
            "--reason", choices=("dependency-restored", "sequence-restored", "handler-repaired")
        )
        parser.add_argument("--limit", type=int, default=25)

    def handle(self, *args, **opts):
        try:
            tenant = None if opts["tenant"] == "global" else UUID(opts["tenant"])
        except ValueError:
            raise CommandError("Invalid tenant scope") from None
        if not 1 <= opts["limit"] <= 100 or (
            opts["operation"] == "replay" and not (opts["reason"] and opts["record"])
        ):
            raise CommandError(
                "Replay needs a record and reason. Inspection accepts 1–100 records."
            )
        outside_transaction()
        # Commit the audit row even when the function denies this scope or replay.
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "SELECT public.nutmegs_event_operation(%s,%s,%s,%s,%s)::text",
                [opts["operation"], tenant, opts["record"], opts["reason"], opts["limit"]],
            )
            result = json.loads(cursor.fetchone()[0])
        if result["status"] != "ok":
            raise CommandError("Event operation " + result["status"])
        self.stdout.write(json.dumps(result))
