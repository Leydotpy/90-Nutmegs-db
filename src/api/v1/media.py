"""Transient response for the future authorized HTTP binding."""

from django.core.exceptions import PermissionDenied
from django.utils import timezone
from rest_framework.response import Response

from domains.media.models import UploadIntent
from domains.media.ports import Transfer


def upload(intent: UploadIntent, grant: Transfer | None) -> Response:
    body: dict = {
        "intent_id": str(intent.pk),
        "asset_id": str(intent.version.asset_id),
        "revision": intent.version.revision,
        "expires_at": intent.expires_at.isoformat(),
        "content_type": intent.content_type,
        "size_bytes": intent.expected_bytes,
    }
    if grant is not None:
        if (
            grant.intent_id != intent.pk
            or not timezone.now() < grant.expires_at <= intent.expires_at
        ):
            raise PermissionDenied
        body["transfer"] = {
            "method": grant.method,
            "url": grant.url,
            "expires_at": grant.expires_at.isoformat(),
        }
    return Response(
        body, headers={"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}
    )
