# 90nutmegs Django backend

The greenfield project runs from this directory on Python 3.14.8 and PostgreSQL 17.12. Its dependencies, settings, database and migrations are independent of the historical application at the repository root.

## Run locally with Docker

From the rewrite checkout, run the following commands. Docker Compose creates a dedicated database, waits for it, applies migrations and then starts Django.

~~~sh
cd src
cp .env.example .env
docker compose up --build -d
curl --fail --retry 15 --retry-all-errors --retry-delay 1 http://127.0.0.1:8010/health/live/
curl --fail http://127.0.0.1:8010/health/ready/
~~~

The probes return `{"status":"live"}` and `{"status":"ready"}`. A missing schema or unavailable database returns HTTP 503 and `{"status":"unavailable"}` from readiness. Liveness stays available. The HTTP and database ports bind to loopback. Set `GREENFIELD_HTTP_PORT` or `GREENFIELD_DB_PORT` in the local environment file if the defaults are occupied.

The schema is at `/api/v1/schema/`. To try the local admin, run `docker compose exec web python manage.py createsuperuser`, enter an email and password, then open `http://127.0.0.1:8010/admin/`. The production settings expose the probes and public schema. Staff access in production belongs to DJ-06G.

Run `docker compose down` to stop the stack and retain the local database volume.

## Develop and verify

Install uv 0.12.23 and run the commands below from this directory. The Compose development role can create the separate database that Django's test runner needs. Use a dedicated UTF-8 PostgreSQL 17 instance and the five `GREENFIELD_DB_*` values in `.env.example` to bring your own database.

~~~sh
cp -n .env.example .env
docker compose up -d --wait db
uv python install 3.14.8
uv sync --locked
uv run --env-file .env ./scripts/check.sh
uv run --env-file .env python manage.py runserver 127.0.0.1:8011
~~~

The check script applies migrations, runs the tests in a fresh test database, checks the lock and installed dependencies, formatting, lint, types and migration drift, compares the generated OpenAPI document and queries PyPI advisories for the locked runtime and optional identity dependencies. The default install excludes the identity extra. The checked-in schema is [openapi.yaml](openapi.yaml).

To exercise the production image with a disposable PostgreSQL instance, run the following commands from this directory. The smoke check starts Gunicorn, tests the probes before and after migration, stops its own database and checks both probes again.

~~~sh
docker build -t nutmegs-greenfield:check .
./scripts/smoke-image.sh nutmegs-greenfield:check
~~~

Management commands default to `config.settings.development`. WSGI and ASGI default to `config.settings.production`, which requires an explicit secret, host allowlist and database environment. Production migrations run as a separate command. The complete role and deployment configuration belongs to DJ-03 and DJ-25. [DJ-02 review packet](../docs/dj-02/REVIEW_PACKET.md)
