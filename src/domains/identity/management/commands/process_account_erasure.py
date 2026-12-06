from datetime import datetime
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from domains.identity.lifecycle import LifecycleConflict, acknowledge, reconcile, set_hold
from domains.identity.models import ErasureRequest, IdentityHold


class Command(BaseCommand):
    help = "Reconcile pending erasures, record an owner's receipt, or administer a scoped hold."

    def add_arguments(self, parser):
        commands = parser.add_subparsers(dest="action", required=True)
        sweep = commands.add_parser("reconcile")
        sweep.add_argument("--request", type=UUID)
        sweep.add_argument("--limit", type=int, default=100)
        sweep.add_argument("--after", type=UUID)
        receipt = commands.add_parser("acknowledge")
        receipt.add_argument("request", type=UUID)
        receipt.add_argument("owner")
        receipt.add_argument("evidence", type=UUID)
        for op in ("hold", "release"):
            hold = commands.add_parser(op)
            hold.add_argument("subject", type=UUID)
            hold.add_argument("scope", choices=IdentityHold.Scope.values)
            hold.add_argument("ticket", type=UUID)
            if op == "hold":
                hold.add_argument("review_at", type=datetime.fromisoformat)

    def handle(self, *args, **options):
        action = options["action"]
        try:
            if action == "reconcile":
                if options["request"]:
                    self.stdout.write("completed" if reconcile(options["request"]) else "pending")
                    return
                if not 1 <= options["limit"] <= 500:
                    raise CommandError("Batch limit must be between 1 and 500.")
                cases = ErasureRequest.objects.filter(completed_at__isnull=True).order_by("pk")
                if options["after"]:
                    cases = cases.filter(pk__gt=options["after"])
                keys = list(cases.values_list("pk", flat=True)[: options["limit"]])
                completed = sum(reconcile(key) for key in keys)
                overdue = ErasureRequest.objects.filter(
                    pk__in=keys, due_at__lte=timezone.now(), completed_at__isnull=True
                ).count()
                self.stdout.write(
                    f"Overdue {overdue}. Examined {len(keys)}, completed {completed}. Next cursor {keys[-1] if keys else 'end'}."
                )
            elif action == "acknowledge":
                acknowledge(options["request"], options["owner"], options["evidence"])
            else:
                deadline = options.get("review_at")
                if deadline and timezone.is_naive(deadline):
                    raise CommandError("Use a timezone-aware review time.")
                set_hold(
                    options["subject"],
                    IdentityHold.Scope(options["scope"]),
                    options["ticket"],
                    deadline,
                    release=action == "release",
                )
        except (ObjectDoesNotExist, PermissionDenied, LifecycleConflict) as exc:
            raise CommandError("Erasure operation denied or stale.") from exc
