from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError, connection
from redis.exceptions import RedisError


def web_dependencies() -> dict[str, bool]:
    from domains.identity.models import User

    try:
        User.objects.exists()
        database = True
        if settings.ENFORCE_DB_ROLE:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR
                        has_database_privilege(current_database(), 'CREATE') OR
                        has_schema_privilege(current_schema(), 'CREATE') OR
                        pg_has_role(t.relowner, 'USAGE'))
                    FROM pg_roles r, pg_class t
                    WHERE r.rolname = current_user AND t.oid = 'identity_user'::regclass
                """)
                database = bool(cursor.fetchone()[0])
    except DatabaseError:
        database = False
    try:
        cache.set("runtime:readiness", 1, timeout=5)
        rate_cache = cache.get("runtime:readiness") == 1
    except OSError, RedisError:
        rate_cache = False
    return {"database": database, "rate_cache": rate_cache}


def close_web_connections() -> None:
    from django.db import connections

    connections.close_all()
    if settings.DATABASES["default"]["OPTIONS"].get("pool"):
        connections["default"].close_pool()  # type: ignore[attr-defined]  # PostgreSQL backend API
