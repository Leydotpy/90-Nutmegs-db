"""Validated connection and trust settings shared by the process entry points."""

import os
import re
import ssl
from ipaddress import IPv4Network, IPv6Network, ip_address, ip_network
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from redis.backoff import NoBackoff
from redis.retry import Retry

PREFIX = "GREENFIELD_"


def invalid(name: str, reason: str) -> ImproperlyConfigured:
    return ImproperlyConfigured(f"{PREFIX}{name} {reason}")


def value(name: str, default: str = "") -> str:
    result = os.environ.get(PREFIX + name, default).strip()
    if not result:
        raise invalid(name, "is required")
    return result


def secret(name: str, default: str = "") -> str:
    key = PREFIX + name
    if key + "_FILE" not in os.environ:
        return value(name, default)
    if key in os.environ:
        raise invalid(name, "must have a single secret source")
    try:
        result = Path(value(name + "_FILE")).read_text().rstrip("\r\n")
    except OSError, UnicodeError:
        raise invalid(name + "_FILE", "is unreadable") from None
    if not result:
        raise invalid(name + "_FILE", "is empty")
    return result


def integer(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        result = int(value(name, str(default)))
    except ValueError:
        raise invalid(name, "must be an integer") from None
    if not minimum <= result <= maximum:
        raise invalid(name, f"must be between {minimum} and {maximum}")
    return result


def host(name: str, raw: str) -> str:
    raw = raw.lower()
    try:
        ip = ip_address(raw[1:-1] if raw.startswith("[") and raw.endswith("]") else raw)
    except ValueError:
        if len(raw) <= 253 and all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in raw.split(".")
        ):
            return raw
    else:
        return f"[{ip}]" if ip.version == 6 else str(ip)
    raise invalid(name, "requires exact hostnames or IP addresses")


def origin(name: str, raw: str) -> str:
    try:
        url = urlsplit(raw)
        hostname = host(name, url.hostname or "")
        port = url.port
        if (
            url.scheme == "https"
            and port != 0
            and not any(char.isspace() for char in raw)
            and raw == raw.strip()
            and not url.username
            and url.password is None
            and url.netloc
            and url.path in ("", "/")
            and not url.query
            and not url.fragment
            and "@" not in raw
            and "\\" not in raw
        ):
            return "https://" + hostname + (f":{port}" if port and port != 443 else "")
    except ValueError:
        pass
    raise invalid(name, "requires an exact HTTPS origin")


def items(name: str) -> list[str]:
    return [
        piece.strip() for piece in os.environ.get(PREFIX + name, "").split(",") if piece.strip()
    ]


def proxy_networks() -> tuple[IPv4Network | IPv6Network, ...]:
    try:
        networks = tuple(ip_network(entry, strict=True) for entry in items("TRUSTED_PROXIES"))
    except ValueError:
        raise invalid("TRUSTED_PROXIES", "requires IP addresses or CIDRs") from None
    if any(net.prefixlen == 0 for net in networks):
        raise invalid("TRUSTED_PROXIES", "must identify the actual ingress network")
    return networks


def ca_file() -> str:
    name = value("CA_FILE", ssl.get_default_verify_paths().cafile or "")
    if not Path(name).is_file():
        raise invalid("CA_FILE", "must point to a readable CA bundle")
    return name


def kv_url(name: str, secure: bool) -> str:
    port = 56379 if name == "CACHE_URL" else 56380
    raw = secret(name, "" if secure else f"redis://127.0.0.1:{port}/0")
    try:
        url = urlsplit(raw)
        if (
            url.scheme in ({"rediss"} if secure else {"redis", "rediss"})
            and url.hostname
            and (url.port is None or url.port > 0)
            and not url.query
            and not url.fragment
            and re.fullmatch(r"/(?:0|[1-9][0-9]?)", url.path)
            and (not secure or url.password)
        ):
            return raw
    except ValueError:
        pass
    raise invalid(
        name,
        "requires a valid service URL and database index; production requires authenticated TLS",
    )


def tls_options(url: str) -> dict[str, Any]:
    if url.startswith("rediss://"):
        return {
            "ssl_cert_reqs": ssl.CERT_REQUIRED,
            "ssl_check_hostname": True,
            "ssl_ca_certs": ca_file(),
        }
    return {}


def cache_config(secure: bool) -> dict[str, Any]:
    url = kv_url("CACHE_URL", secure)
    pool = integer("CACHE_POOL_SIZE", 8, 1, 64)
    # Django caches keep a backend per thread (one redis-py pool each).
    threads = integer("WEB_THREADS", 2, 1, 32)
    workers = integer("WEB_WORKERS", 2, 1, 32)
    replicas = integer("WEB_REPLICAS", 1, 1, 100)
    if 2 * replicas * workers * threads * pool + 4 > integer("CACHE_CLIENT_BUDGET", 96, 5, 100000):
        raise invalid(
            "CACHE_CLIENT_BUDGET", "cannot cover rolling cache pools and operator capacity"
        )
    return {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": url,
            "KEY_PREFIX": "nutmegs",
            "TIMEOUT": 300,
            "OPTIONS": {
                "max_connections": pool,
                "retry": Retry(NoBackoff(), 0),
                "socket_connect_timeout": 1,
                "socket_timeout": 1,
                **tls_options(url),
            },
        }
    }


def database(secure: bool, migration: bool = False) -> dict[str, Any]:
    # One pool per Gunicorn process. Reserve capacity for the migration role,
    # operators and the old web replicas during a rolling replacement.
    pool = integer("DB_POOL_SIZE", 2, 1, 32)
    workers = integer("WEB_WORKERS", 2, 1, 32)
    replicas = integer("WEB_REPLICAS", 1, 1, 100)
    reserve = integer("DB_RESERVED", 5, 1, 1000)
    if 2 * replicas * workers * pool + reserve > integer("DB_BUDGET", 30, 3, 10000):
        raise invalid("DB_BUDGET", "cannot cover rolling web pools and reserved connections")
    options: dict[str, Any] = {
        "connect_timeout": 3,
        "options": "-c statement_timeout="
        + ("120000" if migration else "5000")
        + " -c lock_timeout=2000 -c idle_in_transaction_session_timeout=15000",
        "application_name": "nutmegs-migrate" if migration else "nutmegs-web",
    }
    if secure:
        options.update(sslmode="verify-full", sslrootcert=ca_file())
        if not migration:
            options["pool"] = {
                "min_size": 0,
                "max_size": pool,
                "timeout": 2,
                "max_waiting": 8,
                "max_idle": 60,
            }
    return {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": value("DB_NAME", "" if secure else "nutmegs_greenfield"),
            "USER": value("DB_USER", "" if secure else "greenfield"),
            "PASSWORD": secret("DB_PASSWORD")
            if secure
            else os.environ.get("GREENFIELD_DB_PASSWORD", ""),
            "HOST": value("DB_HOST", "" if secure else "127.0.0.1"),
            "PORT": str(integer("DB_PORT", 0 if secure else 55432, 1, 65535)),
            "CONN_MAX_AGE": 0,
            "OPTIONS": options,
        }
    }
