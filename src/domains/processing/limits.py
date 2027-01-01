"""Admission is serialized for the currently supported platform tenant."""

from datetime import timedelta

from django.db import connection
from django.utils import timezone

from domains.media.intents import PLATFORM

from .models import ACTIVE, TERMINAL, ProcessingAttempt, ProcessingJob, Workflow

WINDOW = timedelta(minutes=1)
ATTEMPT_TIME = timedelta(minutes=10)
POLL = timedelta(seconds=15)
MAX_PENDING = 64
MAX_WORKFLOWS = 12
MAX_ACTIVE = 8
MAX_RATE = 24


class Busy(Exception):
    """Defer the operation without allocating another lease."""


def _serialize() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", (90, 10))


def admit(count: int) -> None:
    _serialize()
    recent = Workflow.objects.filter(tenant_id=PLATFORM, created_at__gte=timezone.now() - WINDOW)
    pending = ProcessingJob.objects.filter(workflow__tenant_id=PLATFORM).exclude(state__in=TERMINAL)
    if recent.count() >= MAX_WORKFLOWS or pending.count() + count > MAX_PENDING:
        raise Busy


def capacity(optional: bool) -> bool:
    _serialize()
    attempts = ProcessingAttempt.objects.filter(job__workflow__tenant_id=PLATFORM)
    reserve = 1 if optional else 0
    return (
        attempts.filter(state__in=ACTIVE).count() < MAX_ACTIVE - reserve
        and attempts.filter(submitted_at__gte=timezone.now() - WINDOW).count() < MAX_RATE - reserve
    )
