#!/bin/sh
# Real TLS services, native image entry points, isolated disposable credentials.
set -eu
cd "$(dirname "$0")/.."
WEB_IMAGE=${1:?provide the web image}
JOBS_IMAGE=${2:?provide the lightweight worker image}
SMOKE_DIR=$(mktemp -d)
export WEB_IMAGE JOBS_IMAGE SMOKE_DIR
project="greenfield-smoke-$$"
compose() { docker compose -p "$project" -f tests/compose.runtime.yaml "$@"; }
cleanup() { compose down -v --remove-orphans >/dev/null 2>&1 || true; rm -rf "$SMOKE_DIR"; }
trap cleanup EXIT
python3 tests/runtime_fixture.py "$SMOKE_DIR"
compose up -d --wait db cache broker
compose exec -T db psql -Xq -v ON_ERROR_STOP=1 -U postgres -d smoke < "$SMOKE_DIR/roles.sql"
compose up -d web
server=$(compose port web 8000)
probe() {
    python3 - "$server" "$@" <<'PY'
import json, sys, time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
address, path, status, expected = sys.argv[1:]
opener = build_opener(ProxyHandler({}))
for i in range(30):
    try:
        request = Request(f"http://{address}/health/{path}/", headers={"Host":"auth.example.org"})
        try:
            res = opener.open(request, timeout=7)
        except HTTPError as exc:
            res = exc
        with res:
            assert res.status == int(status) and json.load(res) == {"status": expected}
            assert res.headers["Cache-Control"] == "no-store"
        break
    except (URLError, ConnectionError, AssertionError):
        if i == 29: raise
        time.sleep(0.5)
print(path, status, expected)
PY
}
probe live 200 live
probe ready 503 unavailable
compose run --rm --no-deps migrate
compose run --rm --no-deps migrate
probe ready 200 ready
compose exec -T web python -m config.runtime check-web
compose exec -T web python - <<'PY'
import importlib.util, os, shutil
from config.asgi import application
from integrations.registry import EVENTS
from nutmegs.contracts.v1 import services_pb2
from pathlib import Path
assert "identity.lifecycle.changed" in EVENTS and services_pb2.Event.DESCRIPTOR.name == "Event"
assert not Path("tests/service_fakes.py").exists()
assert not Path("event_transport/.venv").exists()
from django.test import Client
from django.db import DatabaseError, connection, transaction
with connection.cursor() as cursor:
    cursor.execute("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
    assert cursor.fetchone()[0]
    try:
        with transaction.atomic():
            cursor.execute("CREATE TABLE smoke_write_forbidden(id int)")
    except DatabaseError as exc:
        assert exc.__cause__.sqlstate == "42501"
    else:
        raise AssertionError("Web credentials allow DDL")
assert os.getuid() != 0 and not shutil.which("ffmpeg")
for module in ("celery", "torch", "transformers", "openai", "faiss", "ffmpeg", "grpc_tools", "jrtc", "broka", "pycflare"):
    assert importlib.util.find_spec(module) is None, module
c = Client(HTTP_HOST="auth.example.org")
assert c.get("/admin/", secure=True).status_code == 404
assert c.get("/api/v1/schema/", secure=True).status_code == 200
PY
compose up -d worker scheduler
compose exec -T worker python -m config.runtime check-broker
for attempt in $(seq 1 40); do
    if compose logs --no-color worker | grep -q '"event":"worker_heartbeat"'; then break; fi
    sleep 1
done
compose logs --no-color worker | grep -q '"event":"worker_heartbeat"'
# Bad passwords, private URLs and signing material must never leave the processes.
compose logs --no-color web worker scheduler > "$SMOKE_DIR/logs"
python3 - "$SMOKE_DIR" <<'PY'
from pathlib import Path
from urllib.parse import urlsplit
import sys
d = Path(sys.argv[1]); logs = (d/"logs").read_text()
for file in ("web.env","jobs.env"):
    for line in (d/file).read_text().splitlines():
        key, value = line.split("=", 1)
        if key.endswith(("_PASSWORD","SECRET_KEY")): assert value not in logs
        if key.endswith("_URL"): assert urlsplit(value).password not in logs
assert "BEGIN PRIVATE KEY" not in logs  # pragma: allowlist secret (negative assertion)
PY
compose stop -t 24 scheduler worker
for role in scheduler worker; do
    test "$(docker inspect -f '{{.State.ExitCode}}' "$(compose ps -aq "$role")")" = 0
done
compose stop -t 20 broker
if compose run --rm --no-deps worker python -m config.runtime check-broker > "$SMOKE_DIR/broker-check"; then
    exit 1
fi
grep -q '"broker": false' "$SMOKE_DIR/broker-check"
probe ready 200 ready
compose stop -t 5 cache
probe ready 503 unavailable
probe live 200 live
compose start cache
probe ready 200 ready
compose stop -t 5 db
probe ready 503 unavailable
probe live 200 live
compose start db
probe ready 200 ready
PGHOST=127.0.0.1
PGPORT=$(compose port db 5432 | cut -d: -f2)
PGDATABASE=smoke
PGUSER=postgres
PGPASSWORD=$(sed -n 's/^POSTGRES_PASSWORD=//p' "$SMOKE_DIR/postgres.env")
PGSSLMODE=verify-full
PGSSLROOTCERT="$SMOKE_DIR/ca.crt"
export PGHOST PGPORT PGDATABASE PGUSER PGPASSWORD PGSSLMODE PGSSLROOTCERT
uv run --locked --group jobs python tests/drain_web.py "$server" --container "$(compose ps -q web)"
compose stop -t 24 web
test "$(docker inspect -f '{{.State.ExitCode}}' "$(compose ps -aq web)")" = 0
