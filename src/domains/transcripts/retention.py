"""Reconcile text against durable media and catalogue tombstones, without provider I/O."""

from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from domains.media.models import AssetVersion, Role, State
from domains.media.services import retire
from domains.processing.models import ProcessingAttempt

from .models import Chapter, Revision, Segment, Status, TextRequest
from .validation import integer


def _obsolete() -> Q:
    newer = AssetVersion.objects.filter(
        asset_id=OuterRef("source__asset_id"),
        revision__gt=OuterRef("source__revision"),
        registration__isnull=False,
    )
    return (
        ~Q(source__state=State.READY)
        | Q(Exists(newer))
        | ~Q(episode_version=F("edition__episode__version"))
        | Q(canonical__status=Status.ERASED)
    )


@transaction.atomic
def sweep(*, limit: int = 10) -> tuple[int, int]:
    """Bound each pass independently. Preserve non-content lineage and replay evidence."""
    integer(limit, 1, 25)
    now = timezone.now()
    rows = list(
        Revision.objects.select_for_update(of=("self",), skip_locked=True)
        .exclude(status=Status.ERASED)
        .filter(
            _obsolete() | (Q(attempt__isnull=False) & ~Q(attempt__destination__state=State.READY))
        )
        .order_by("created_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
    Revision.objects.filter(pk__in=rows).update(status=Status.ERASED, erased_at=now, summary="")
    Segment.objects.filter(revision_id__in=rows).delete()
    Chapter.objects.filter(revision_id__in=rows).delete()
    # A conflicting edit also invalidates work which never produced an accepted revision.
    accepted = Revision.objects.filter(attempt__job_id=OuterRef("job_id"))
    stale = ~Q(expected=F("edition__version")) & ~Q(Exists(accepted))
    requests = list(
        TextRequest.objects.select_for_update(of=("self",), skip_locked=True)
        .filter(_obsolete() | stale, invalidated_at=None)
        .order_by("created_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
    TextRequest.objects.filter(pk__in=requests).update(invalidated_at=now)
    # Revisit even previously invalidated jobs. A result or a lock may have arrived late.
    abandoned = ProcessingAttempt.objects.filter(
        job__textrequest__invalidated_at__isnull=False
    ).values("destination_id")
    outputs = (
        AssetVersion.objects.select_for_update(of=("self",), skip_locked=True)
        .filter(
            pk__in=abandoned,
            state=State.READY,
            registration__variant__role=Role.TRANSCRIPT,
        )
        .order_by("pk")[:limit]
    )
    for output in outputs:
        retire(output, State.WITHDRAWN, "obsolete_text")
    return len(rows), len(requests)
