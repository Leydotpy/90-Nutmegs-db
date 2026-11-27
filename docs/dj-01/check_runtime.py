"""Exercise DJ-01's runtime on a disposable Unix-socket PostgreSQL 17 database."""

import argparse
import sys
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path
from uuid import UUID, uuid4


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "socket_dir", type=Path, help="Unix socket directory of the disposable cluster"
    )
    parser.add_argument("--port", type=int, default=5432)
    args = parser.parse_args()
    socket = args.socket_dir.resolve()
    if not (socket / f".s.PGSQL.{args.port}").is_socket():
        parser.error("supply the socket of a running disposable PostgreSQL cluster")

    import django
    from django.conf import settings
    from django.db import IntegrityError, connection, transaction

    settings.configure(
        INSTALLED_APPS=[],
        USE_TZ=True,
        TIME_ZONE="UTC",
        DATABASES={
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": "postgres",
                "HOST": str(socket),
                "PORT": args.port,
            }
        },
    )
    django.setup()
    if find_spec("allauth.idp.oidc") is None:
        raise RuntimeError("allauth OIDC package is missing")
    for dist in ["Django", "djangorestframework", "django-allauth", "psycopg"]:
        print(dist, version(dist))
    print("Python", sys.version.split()[0])

    def expect_rejection(sql: str, params: tuple[UUID, str | UUID], sqlstate: str) -> None:
        with connection.cursor() as cursor:
            try:
                with transaction.atomic():
                    cursor.execute(sql, params)
            except IntegrityError as exc:
                actual = getattr(exc.__cause__, "sqlstate", None)
                if actual != sqlstate:
                    raise AssertionError(f"Expected SQLSTATE {sqlstate}, got {actual}") from exc
            else:
                raise AssertionError(f"Missing expected constraint rejection {sqlstate}")

    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_setting('server_version_num')::int, current_setting('TimeZone')"
        )
        server, zone = cursor.fetchone()
        if server // 10000 != 17 or zone != "UTC":
            raise RuntimeError(f"Expected PostgreSQL 17 and UTC, got {server} and {zone}")
        print("PostgreSQL", server, "timezone", zone)
        cursor.execute("""
            CREATE TEMP TABLE dj01_email_sample (
                id uuid PRIMARY KEY,
                email text COLLATE "C" UNIQUE NOT NULL
                    CHECK (email <> '' AND
                           email = normalize(lower(btrim(email) COLLATE pg_c_utf8), NFC))
            ) ON COMMIT DROP
        """)
        insert_email = "INSERT INTO pg_temp.dj01_email_sample VALUES (%s, %s)"
        cursor.execute(insert_email, (uuid4(), "café@example.test"))
        expect_rejection(insert_email, (uuid4(), "CAFÉ@example.test"), "23514")
        expect_rejection(insert_email, (uuid4(), "cafe\u0301@example.test"), "23514")
        expect_rejection(insert_email, (uuid4(), "café@example.test"), "23505")
        cursor.execute("""
            CREATE TEMP TABLE dj01_season_sample (
                show_id uuid, season_id uuid, PRIMARY KEY (show_id, season_id)
            ) ON COMMIT DROP
        """)
        cursor.execute("""
            CREATE TEMP TABLE dj01_episode_sample (
                show_id uuid NOT NULL, season_id uuid,
                FOREIGN KEY (show_id, season_id) REFERENCES pg_temp.dj01_season_sample
            ) ON COMMIT DROP
        """)
        show, season = uuid4(), uuid4()
        cursor.execute("INSERT INTO pg_temp.dj01_season_sample VALUES (%s, %s)", (show, season))
        insert_episode = "INSERT INTO pg_temp.dj01_episode_sample VALUES (%s, %s)"
        cursor.execute(insert_episode, (show, season))
        cursor.execute(insert_episode, (show, None))
        expect_rejection(insert_episode, (uuid4(), season), "23503")
    connection.close()
    print("Canonical email, uniqueness and same-show season constraints passed.")


if __name__ == "__main__":
    main()
