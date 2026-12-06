# 90nutmegs Django backend

The greenfield project runs from this directory on Python 3.14.8, PostgreSQL 17.12 and Valkey 8.1.12. Use the rewrite branch and its own dependency lock.

## Run the backend

From the repository root, run the following commands. Compose starts a dedicated PostgreSQL instance and shared rate-limit cache, runs the one-off migration and starts Django.

~~~sh
cd src
cp .env.example .env
docker compose up --build -d
curl --fail --retry 15 --retry-all-errors --retry-delay 1 http://127.0.0.1:8010/health/live/
curl --fail http://127.0.0.1:8010/health/ready/
~~~

Liveness returns `{"status":"live"}`. Readiness returns `{"status":"ready"}` when the migrated identity table and shared cache are available. If either fails, readiness returns HTTP 503 with `{"status":"unavailable"}`. The schema is served at `/api/v1/schema/`. The staff audit console requires the qualified issuer, an explicit staff appointment and fresh MFA. [Staff verification](../docs/dj-06g/REVIEW_PACKET.md)

To exercise scheduled work, start the jobs profile and watch the worker receive the scheduler's health message. The broker uses a separate Valkey instance.

~~~sh
docker compose --profile jobs up --build -d worker scheduler
docker compose logs -f worker
~~~

All published ports bind to loopback. Adjust the port and matching host-side connection URL in `.env` if necessary. Run `docker compose --profile jobs down` to stop the local stack and retain the PostgreSQL volume.

## Develop and verify

Install uv 0.12.23 and run the following commands from this directory. The local database role can create the separate database that Django's test runner needs.

~~~sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
uv python install 3.14.8
uv sync --locked --group jobs
uv run --group jobs --env-file .env ./scripts/check.sh
uv run --env-file .env python manage.py runserver 127.0.0.1:8010
~~~

Open `http://localhost:8010/accounts/signup/` to test registration on the configured account host. For manual email verification or recovery, run a local SMTP catcher on loopback and set `GREENFIELD_DEV_SMTP_PORT` to its port before starting the local Django server. Read the code in the catcher’s inbox. The default development and test mailbox is in memory. [Browser endpoints and status codes](../contracts/IDENTITY_CLIENT_CONTRACT.md#browser-accounts)

Run `uv run --locked --group jobs --env-file .env python manage.py test tests.test_social_accounts --settings=config.settings.test` for Google and Apple callback and linking tests with locally signed fixtures. The web process displays providers once their server registrations are configured. [Social account setup](../contracts/IDENTITY_CLIENT_CONTRACT.md#provider-registration-checklist)

The checks cover dependency consistency, Ruff, mypy, migration drift, tests, OpenAPI and Protobuf compatibility, advisories and secret detection. To exercise both production image profiles, use the following commands. The smoke test provisions isolated TLS services, generates disposable keys and cleans up afterward.

~~~sh
docker build -t nutmegs-greenfield:check .
docker build --build-arg PROFILE=worker -t nutmegs-greenfield-jobs:check .
./scripts/smoke-image.sh nutmegs-greenfield:check nutmegs-greenfield-jobs:check
~~~

[Durable events and broker testing](../docs/dj-05/OPERATIONS.md) · [Service contracts and verification](../contracts/v1/README.md) · [Runtime settings and operator checks](RUNTIME.md) · [OpenAPI baseline](openapi.yaml)

From this directory, run `./scripts/check-mfa.sh lifecycle` to qualify account revocation across Listener, Studio and Admin. The normal application suite includes erasure holds, signed-session backfill, scoped owner receipts and the rollback-only Clerk rehearsal. [Reviewer steps](../docs/dj-06h/REVIEW_PACKET.md)
