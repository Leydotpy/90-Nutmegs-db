#!/bin/sh
# Exercise the production image with a new disposable PostgreSQL instance.
set -eu
image=${1:?pass the built image tag}
run="dj02-$(date +%s)-$$"
db="$run-db"
web="$run-web"
cleanup() {
    docker rm -fv "$web" "$db" >/dev/null 2>&1 || true
    docker network rm "$run" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker network create "$run" >/dev/null
docker run -d --name "$db" --network "$run" --network-alias db \
    --tmpfs /var/lib/postgresql/data:rw,size=256m \
    -e POSTGRES_USER=greenfield -e POSTGRES_DB=smoke -e POSTGRES_PASSWORD=local-smoke \
    postgres:17.12-bookworm >/dev/null
docker run -d --name "$web" --network "$run" \
    -e GREENFIELD_DB_HOST=db -e GREENFIELD_DB_PORT=5432 -e GREENFIELD_DB_NAME=smoke \
    -e GREENFIELD_DB_USER=greenfield -e GREENFIELD_DB_PASSWORD=local-smoke \
    -e GREENFIELD_ALLOWED_HOSTS=localhost \
    -e GREENFIELD_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(64))')" \
    "$image" >/dev/null

probe() {
    docker exec -i "$web" python - "$@" <<'PY'
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

name, expected_code, value = sys.argv[1:]
for attempt in range(30):
    try:
        try:
            response = urlopen(f"http://localhost:8000/health/{name}/", timeout=5)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == int(expected_code), response.status
            assert json.load(response) == {"status": value}
            assert response.headers["Cache-Control"] == "no-store"
        print(f"{name} {expected_code} {value}", flush=True)
        break
    except (URLError, TimeoutError):
        if attempt == 29:
            raise
        time.sleep(1)
PY
}

probe live 200 live
probe ready 503 unavailable
# pg_isready over TCP waits for the post-init server, even with an empty schema.
for attempt in $(seq 1 30); do
    if docker exec "$db" pg_isready -q -h 127.0.0.1 -U greenfield -d smoke; then break; fi
    sleep 1
done
docker exec "$db" pg_isready -q -h 127.0.0.1 -U greenfield -d smoke
probe ready 503 unavailable
docker exec "$web" python manage.py migrate --noinput
docker exec "$web" python manage.py migrate --check
docker exec "$web" python -c 'import os; from config.asgi import application; assert os.getuid() != 0'
docker exec "$web" python manage.py shell -c \
    'from django.test import Client; c = Client(HTTP_HOST="localhost"); assert c.get("/admin/", secure=True).status_code == 404; assert c.get("/api/v1/schema/", secure=True).status_code == 200'
probe ready 200 ready
docker stop -t 5 "$db" >/dev/null
probe ready 503 unavailable
probe live 200 live
