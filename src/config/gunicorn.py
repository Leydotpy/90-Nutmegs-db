from config.environment import integer
from config.telemetry import LOGGING

bind = f"0.0.0.0:{integer('WEB_PORT', 8000, 1, 65535)}"
workers = integer("WEB_WORKERS", 2, 1, 32)
threads = integer("WEB_THREADS", 2, 1, 32)
timeout = 30
graceful_timeout = 20
keepalive = 3
forwarded_allow_ips = ""
forwarder_headers = ""
accesslog = None  # The application emits a structured event without the query string.
logconfig_dict = LOGGING
