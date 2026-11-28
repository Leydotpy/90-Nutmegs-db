import logging
from ipaddress import ip_address
from time import monotonic

from django.conf import settings
from django.http import HttpRequest, HttpResponse

from config.telemetry import correlation_id, identifier, request_id

log = logging.getLogger(__name__)


class RequestContext:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        meta = request.META
        proto = meta.pop("HTTP_X_FORWARDED_PROTO", None)
        # Address-based rate limits use the actual peer unless a trusted ingress
        # overwrites both forwarding headers with single, validated values.
        forwarded = meta.pop("HTTP_X_FORWARDED_FOR", None)
        for key in (
            "HTTP_FORWARDED",
            "HTTP_X_FORWARDED_HOST",
            "HTTP_X_FORWARDED_PORT",
            "HTTP_X_REAL_IP",
        ):
            meta.pop(key, None)
        try:
            peer = ip_address(meta.get("REMOTE_ADDR", ""))
        except ValueError:
            peer = None
        if peer and any(peer in net for net in settings.TRUSTED_PROXY_NETWORKS):
            if proto == "https":
                meta["HTTP_X_FORWARDED_PROTO"] = "https"
            if forwarded:
                try:
                    meta["REMOTE_ADDR"] = str(ip_address(forwarded))
                except ValueError:
                    pass

        rid = identifier(meta.get("HTTP_X_REQUEST_ID"))
        cid = identifier(meta.get("HTTP_X_CORRELATION_ID"), rid)
        rt, ct = request_id.set(rid), correlation_id.set(cid)
        start = monotonic()
        try:
            response = self.get_response(request)
            response["X-Request-ID"], response["X-Correlation-ID"] = rid, cid
            log.info(
                "request",
                extra={
                    "event": "http_request",
                    "status": response.status_code,
                    "duration_ms": round((monotonic() - start) * 1000),
                },
            )
            return response
        finally:
            request_id.reset(rt)
            correlation_id.reset(ct)
