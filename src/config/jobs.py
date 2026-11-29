"""Lightweight runtime queue. The only scheduled message is an expiring health pulse."""

import logging
import logging.config

from celery import Celery, signals  # type: ignore[import-untyped]
from kombu import Queue

from config import environment as env
from config.runtime import secure_environment
from config.telemetry import LOGGING, correlation_id, identifier

secure = secure_environment()
if secure:
    from integrations.wiring import check_required_adapters

    check_required_adapters()
url = env.kv_url("BROKER_URL", secure)
app = Celery("greenfield_runtime", broker=url, fixups=[])
interval = env.integer("HEARTBEAT_SECONDS", 30, 2, 300)
app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    task_default_queue="runtime",
    task_queues=(Queue("runtime"),),
    task_create_missing_queues=False,
    broker_use_ssl=env.tls_options(url) or None,
    broker_pool_limit=2,
    broker_connection_timeout=2,
    broker_connection_max_retries=3,
    broker_transport_options={
        "socket_connect_timeout": 2,
        "socket_timeout": 2,
        "max_connections": 8,
        "visibility_timeout": 60,
        "global_keyprefix": "nutmegs:",
    },
    task_publish_retry_policy={"max_retries": 2, "interval_start": 0.2, "interval_max": 1},
    worker_prefetch_multiplier=1,
    worker_enable_remote_control=False,
    task_soft_time_limit=10,
    task_time_limit=15,
    beat_schedule={
        "runtime-health": {
            "task": "runtime.heartbeat",
            "schedule": interval,
            "options": {"expires": interval},
        }
    },
    beat_max_loop_interval=2,
)


@signals.setup_logging.connect
def setup_logging(**kwargs):
    logging.config.dictConfig(LOGGING)


@signals.before_task_publish.connect
def attach_correlation(headers=None, **kwargs):
    if headers is not None:
        headers["correlation_id_context"] = identifier(
            headers.get("correlation_id_context"), correlation_id.get()
        )


@app.task(name="runtime.heartbeat", bind=True)
def heartbeat(self) -> None:
    context = (self.request.headers or {}).get("correlation_id_context")
    token = correlation_id.set(identifier(context))
    try:
        logging.getLogger(__name__).info("heartbeat", extra={"event": "worker_heartbeat"})
    finally:
        correlation_id.reset(token)
