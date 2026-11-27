# DJ-02 review packet

**READY_FOR_REVIEW · 27 November 2026.** A clean checkout builds and starts the first greenfield Django backend. GitHub Actions passed the PostgreSQL job on the implementation commit. [Implementation 0d2499f](https://github.com/Leydotpy/90-Nutmegs-db/commit/0d2499fe848638f62294f372bf23cf2daf770f79) · [Actions run 46035332882](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46035332882)

| Review item | Evidence |
|---|---|
| Base and permission | Branch `rewrite/django-greenfield`, clean at `e8fba5d644205eada00e9331df3b5f9682ba6aea`. The reviewer's instruction “lets move on to the next task” was recorded as approval of DJ-01. DJ-02 was the sole eligible concern. |
| Inputs | DJ-01 ADRs 0001–0003 govern the runtime, identity and HTTP surface. The DJ-02 brief maps historical SF-01–SF-04 through the traceability and source-section maps. The approved historical application is pinned at `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. |
| Project and build | `src/pyproject.toml`, its own uv lock, environment template, Dockerfile and Compose file define the target. `src/config/` owns settings and entry points. The build context contains only target code and lock inputs. |
| Schema owner | `domains.identity` owns the UUIDv4 user, canonical email, email-aware manager, local admin and `identity.0001_initial`. Django owns its standard auth, admin, content type and session tables. |
| HTTP owner | `src/api/` owns the two operational probes and the versioned public schema endpoint. The committed OpenAPI document is generated from the routes. |
| Verification | `src/tests/`, `src/scripts/` and the greenfield GitHub workflow exercise the target independently. [Local testing guide](../../src/README.md) · [Workflow](../../.github/workflows/django-greenfield.yml) |

## Acceptance evidence

Each command in the following table exited 0 on the completed run. The clean checkout used CPython 3.14.8, uv 0.12.23, Django 5.2.19, DRF 3.18.3, psycopg 3.3.9 and PostgreSQL 17.12 with UTF-8. Docker supplied disposable databases populated only with synthetic test data.

| Gate | Observed result |
|---|---|
| Clean install and checks · `./scripts/check.sh` in a detached checkout | `uv sync --locked` installed the project into a fresh environment. Installed dependency checks passed. Ruff formatting and lint passed. Mypy passed on 21 source files. `manage.py check --database default` returned zero issues and `makemigrations --check --dry-run` found no drift. |
| Fresh database · `manage.py migrate --noinput` and `migrate --check` | 19 migrations, 10 public tables, one user table. Physical foreign keys from the admin log and both identity permission join tables point at `identity_user.id`. The migration graph places the custom user before the admin log. The database has no `auth_user` table. |
| Regression and isolation · `coverage run manage.py test` | **16 passed, 0 skipped**. Tests cover concurrent canonical email claims, case/Unicode/IDNA, raw writes, immutable UUIDs, real admin login/add/edit, the `createsuperuser` command, failed production startup, HTTP behavior, project import origins and migration discovery. Target statement coverage was 83% in the test process. ASGI, Gunicorn and production URLs also ran in the separate image check. |
| Discovery from repository root · `src/.venv/bin/python src/manage.py test --settings=config.settings.test` | Found the same 16 tests. All passed. DJ-00 and DJ-01 evidence verifiers also passed. Historical application code, lock, settings, CI file and SF tracker have no diff from the base. |
| HTTP contract · `manage.py spectacular --validate --fail-on-warn` and `diff -u` | Generated OpenAPI 3.0.3 matched the committed file byte for byte. Anonymous liveness used zero SQL statements. Readiness performed one read against the identity table. A unit test injected a database error and checked the exact response for disclosure. |
| Container · `docker build` with `src/` context and `./scripts/smoke-image.sh IMAGE` | Non-root Gunicorn and ASGI booted. Real HTTP liveness returned 200. Readiness returned 503 before migration, 200 after migration and 503 after stopping PostgreSQL. Liveness still returned 200 after database loss. Production schema returned 200 over a secure Django request and the admin path returned 404. |
| Local quick start · `docker compose --env-file .env.example up -d --no-build --wait` | Started the tested image with a fresh named volume and loopback ports. PostgreSQL became healthy, the migration service exited 0, and the web service returned both expected probe payloads and a schema byte-identical to the baseline. The guide retries the first request while the local server binds. |
| Dependency audit · hashed `uv export --locked --no-dev --extra identity` and strict `pip-audit` against PyPI | No known vulnerabilities reported for the applicable runtime and optional identity requirements at the time of the run. The default runtime excludes the allauth extra. |
| Hosted CI · workflow `Greenfield Django`, job `postgres` | The push-triggered job passed with a fresh PostgreSQL service. Dependency checks, migrations/tests, schema, audit, Compose validation, image build and real outage smoke all succeeded. [Job steps](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46035332882/job/140629175537) |
| Rollback rehearsal · `manage.py migrate identity zero --plan`, then reverse and reapply | On an empty disposable database Django reversed the three dependent admin migrations and the custom-user migration, including its trigger/function. Reapplying all four succeeded. Migration check and the 16 tests passed again. |
| Patch integrity · `git diff --check` | The scoped patch and documentation passed. No historical branches, database or application source were written. |

## Data, access and compatibility

The only login key is a validated email. Unicode domains become ASCII IDNA labels. The local part preserves dots and plus tags. PostgreSQL lowercases under `pg_c_utf8`, normalizes to NFC and enforces the stored form and bytewise uniqueness. The database also enforces UUIDv4 and prevents changing an existing user ID. Passwords use Django's standard hashers. Local admin access and the management command exercise Django Auth. Public routes expose the probes and the schema described in the local guide. [Identity decision](../adr/0002-identity-and-tenancy.md) · [HTTP decision](../adr/0003-http-and-compatibility.md)

Production settings require explicit host, secret and database configuration and secure cookies. Probe responses use fixed status values, send `Cache-Control: no-store` and carry no credentials. The development stack binds to loopback with a separate database and role. Its role can create the Django test database. DJ-03 owns operational role separation and DJ-25 owns release qualification.

The supplementary `manage.py check --deploy --database default --settings=config.settings.production` exited 0 with two warnings. Django reported `security.W005` for HSTS across subdomains and `security.W021` for browser preload. HTTPS and HSTS are enabled for the serving host. Extending that policy to other hostnames requires deployment ownership and TLS verification.

The local runner initially exhausted its Docker disk while running multiple disposable databases and builds together. Releasing this task's superseded image and build cache, then running the clean suite and image smoke sequentially, produced the recorded passes. The local build used the environment's HTTPS proxy and an ephemeral CA mount. Hosted CI built the same Dockerfile directly.

## Reviewer verification

1. Check out `rewrite/django-greenfield` and follow the Docker quick start. Fetch `/health/live/`, `/health/ready/` and `/api/v1/schema/`. The local guide also covers creating an admin user. [Quick start](../../src/README.md)
2. From `src/` on a dedicated PostgreSQL instance, run `uv run --env-file .env ./scripts/check.sh`. Inspect the schema, concurrency tests and initial migration. [Migration](../../src/domains/identity/migrations/0001_initial.py) · [PostgreSQL and identity tests](../../src/tests/test_identity.py)
3. Build the target-only image and run `./scripts/smoke-image.sh IMAGE`. The script owns and cleans up its containers. Review the hosted run for the same sequence. [GitHub Actions](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46035332882)

## Rollback and handoff

Stop the local services with `docker compose down` to retain their database. Reversing the identity migration **deletes the identity rows and admin log**. The rehearsal used a disposable database. Preserve and restore a backup for any database containing data to keep. There was no deployment or legacy data migration.

All required DJ-02 gates passed. The 407-test historical suite was outside the target-only gate and was last run at DJ-01. Django, PostgreSQL, Docker, GitHub Actions and the PyPI advisory service were real. The redaction unit test injected an exception, and the container test stopped an actual database. Registration, social providers, email delivery, MFA, an OIDC issuer and three-client SSO retain their separate identity and integration gates. Public compatibility redirects, live data imports and release checks retain their later owners.

Human approval of DJ-02 is pending. DJ-03 is the only concern that becomes eligible on that approval.
