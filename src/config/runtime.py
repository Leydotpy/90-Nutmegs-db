"""Process entry points for the greenfield image."""

import argparse
import json
import os
import sys

from django.core.exceptions import ImproperlyConfigured

from config import environment as env


def secure_environment() -> bool:
    name = os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings.production")
    if name not in {
        f"config.settings.{mode}" for mode in ("production", "staging", "development", "test")
    }:
        raise ImproperlyConfigured("Unknown runtime settings module")
    return name in ("config.settings.production", "config.settings.staging")


def migrate(secure: bool) -> int:
    import django
    from django.core.management import call_command
    from django.db import connection

    if secure:
        os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.migration"
    django.setup()
    with connection.cursor() as cursor:
        if secure:
            cursor.execute("""
                SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole)
                       AND has_schema_privilege(current_schema(), 'CREATE')
                FROM pg_roles WHERE rolname = current_user
            """)
            if not cursor.fetchone()[0]:
                print("Migration requires a dedicated schema writer", file=sys.stderr)
                return 1
        cursor.execute("SELECT pg_try_advisory_lock(9003, 1)")
        if not cursor.fetchone()[0]:
            print("Another greenfield migration is running", file=sys.stderr)
            return 1
        try:
            call_command("migrate", interactive=False)
        finally:
            cursor.execute("SELECT pg_advisory_unlock(9003, 1)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "role",
        nargs="?",
        default=os.environ.get("GREENFIELD_IMAGE_ROLE", "web"),
        choices=("web", "worker", "scheduler", "migrate", "events", "check-web", "check-broker"),
    )
    role = parser.parse_args().role
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
    secure = secure_environment()
    if secure and role in ("worker", "scheduler", "check-broker"):
        from integrations.wiring import check_required_adapters

        check_required_adapters()
    if role == "events":
        if secure:
            os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.events"
        os.execv(sys.executable, [sys.executable, "manage.py", "dispatch_events"])
    if role == "migrate":
        return migrate(secure)
    if role == "check-web":
        import django

        django.setup()
        from config.dependencies import close_web_connections, web_dependencies

        try:
            result = web_dependencies()
        finally:
            close_web_connections()
        print(json.dumps(result))
        return int(not all(result.values()))
    if role == "check-broker":
        from redis import Redis, RedisError
        from redis.backoff import NoBackoff
        from redis.retry import Retry

        url = env.kv_url("BROKER_URL", secure)
        try:
            with Redis.from_url(
                url,
                socket_connect_timeout=1,
                socket_timeout=1,
                retry=Retry(NoBackoff(), 0),
                **env.tls_options(url),
            ) as client:
                ready = bool(client.ping())
        except RedisError, OSError:
            ready = False
        print(json.dumps({"broker": ready}))
        return int(not ready)
    if role == "web":
        os.execvp(
            "gunicorn", ["gunicorn", "-c", "python:config.gunicorn", "config.wsgi:application"]
        )
    args = ["celery", "-A", "config.jobs:app", "--quiet"]
    if role == "worker":
        args += [
            "worker",
            "--concurrency",
            str(env.integer("WORKER_CONCURRENCY", 1, 1, 8)),
            "--without-gossip",
            "--without-mingle",
            "--without-heartbeat",
        ]
    else:
        args += ["beat", "--scheduler", "celery.beat:Scheduler", "--pidfile="]
    os.execvp(args[0], args)


if __name__ == "__main__":
    sys.exit(main())
