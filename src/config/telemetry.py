import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import UUID, uuid4

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def identifier(candidate: object, default: str | None = None) -> str:
    if isinstance(candidate, str) and len(candidate) == 36:
        try:
            return str(UUID(candidate))
        except ValueError:
            pass
    return default or str(uuid4())


class SafeFormatter(logging.Formatter):
    """Only emit bounded event fields. Library messages, args and traces may contain credentials."""

    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "event", None)
        data: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "event": event
            if event
            in (
                "http_request",
                "worker_heartbeat",
                "dependency_failure",
                "account_status_denied",
                "catalogue_denied",
                "studio_denied",
                "billing_denied",
                "account_erasure_denied",
                "staff_access_denied",
                "account_mail_delivery_failed",
            )
            else "runtime_log",
        }
        source = (record.name or "").partition(".")[0]
        if source in ("django", "gunicorn", "config", "celery", "kombu", "psycopg"):
            data["component"] = source
        for key in ("status", "duration_ms"):
            number = getattr(record, key, None)
            if isinstance(number, int):
                data[key] = number
        if record.exc_info and record.exc_info[0]:
            data["error_type"] = record.exc_info[0].__name__
        for name, context in (("request_id", request_id), ("correlation_id", correlation_id)):
            if context.get():
                data[name] = context.get()
        return json.dumps(data, separators=(",", ":"))


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"safe": {"()": "config.telemetry.SafeFormatter"}},
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "formatter": "safe",
            "stream": "ext://sys.stdout",
        }
    },
    "root": {"handlers": ["stdout"], "level": "INFO"},
    "loggers": {
        name: {"handlers": ["stdout"], "level": "INFO", "propagate": False}
        for name in (
            "django",
            "django.server",
            "gunicorn.access",
            "gunicorn.error",
            "celery",
            "celery.task",
        )
    },
}
