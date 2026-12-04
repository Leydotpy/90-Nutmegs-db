# Greenfield runtime operations

## Processes and dependencies

Use `python -m config.runtime ROLE`. Production and staging use the same validation with separately provisioned credentials, trust roots, databases, cache, broker and issuer origins. Development and tests select their own explicit settings modules. The web image defaults to Gunicorn and the jobs image defaults to a Celery prefork worker.

| Role | Dependencies and permissions | Exit and health |
|---|---|---|
| `web` | PostgreSQL read/write on applicable application tables and sequences, Valkey rate counters, identity key and mail configuration. The production database role must lack DDL on the application schema and ownership of the identity table. | Liveness needs only HTTP. Readiness checks the migrated table, database privileges and a short-lived cache write/read. Gunicorn gives in-flight requests up to 20 seconds on TERM. |
| `migrate` | An independent schema writer and PostgreSQL credentials. The writer owns the application objects and can create objects in the target schema. | Takes a session advisory lock and exits after Django migrations. A concurrent invocation exits 1 and can be retried. Production rejects superuser, database-creator and role-creator logins. |
| `worker` | Only the ordinary-task broker. Default one child, prefetch one per child, JSON messages, no result backend or remote control. | Handles TERM with a warm shutdown. The soft task limit is 10 seconds and the hard limit is 15. Compose allows 25 seconds to stop. |
| `scheduler` | Only the ordinary-task broker. Run one replica. It sends an expiring `runtime.heartbeat` at a 30-second interval. | Celery Beat uses an in-memory schedule for this repeatable pulse. A restart resumes on the next interval. |

The broker transports disposable infrastructure work. A second pulse only adds a log entry. Domain events, durable publication, job ownership and external processors belong to DJ-04/05/10. The web process has no broker credentials and its health does not depend on the scheduler, SMTP, upstream identity providers or a media processor. Media codecs, ML runtimes and provider model SDKs stay outside both images. Production worker and scheduler credentials do not grant database, mail or signing access.

## Production configuration

Set `DJANGO_SETTINGS_MODULE=config.settings.production`, or `config.settings.staging` for staging. The image defaults to production. Supply secrets by environment injection or by setting the corresponding `_FILE` variable to a mounted text file. Configure one source per secret. Files containing passwords or keys belong to the relevant service identity. PostgreSQL and both Valkey clients verify server certificates and hostnames against `GREENFIELD_CA_FILE` or the system CA bundle.

| Setting | Meaning |
|---|---|
| `GREENFIELD_SECRET_KEY` | Strong Django signing secret, at least 50 characters. |
| `GREENFIELD_ALLOWED_HOSTS`, `GREENFIELD_AUTH_ISSUER` | Explicit comma-separated hostnames and the exact HTTPS issuer origin. The issuer hostname must be in the allowlist. Use a different configured issuer per environment. The allauth adapter's issuer comes from this setting. |
| `GREENFIELD_OIDC_SIGNING_KEY` | PEM-encoded RSA private key of at least 2048 bits. Store it independently from the Django secret. DJ-06D owns key-ring rotation, actual issuer discovery and token qualification. |
| `GREENFIELD_DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Supply each with the `GREENFIELD_` prefix. Inject the schema writer's credentials only into the migration command. Web pools use TLS `verify-full`. Grant the web role schema usage, appropriate DML and sequence access, including default grants on objects the writer creates. The smoke fixture shows the precise grants for its disposable database. |
| `GREENFIELD_CACHE_URL` | An authenticated `rediss://` service URL with a database index. Django's default cache is shared across replicas, including allauth's rate-limit counters. Production rejects plaintext and URL query overrides. |
| `GREENFIELD_BROKER_URL` | A separate authenticated `rediss://` service URL for the jobs processes. Use isolated credentials, service endpoint and memory quota. Use percent encoding for credentials inside a URL. |
| `GREENFIELD_EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASSWORD`, `EMAIL_FROM` | Supply each with the `GREENFIELD_` prefix. Django SMTP uses verified STARTTLS, a five-second timeout and port 587 by default. Allauth uses the account mail adapter. Verify real delivery in DJ-24. Development and test mail stays in process. |
| `GREENFIELD_TRUSTED_PROXIES` | Optional comma-separated peer IPs or CIDRs. Default empty. Ingress must overwrite forwarded scheme and client address with single values. Forwarded host is discarded. The direct peer is used otherwise. Configure ASGI ingress to pass the original socket peer and leave forwarding to the application. |
| `GREENFIELD_CSRF_ORIGINS`, `GREENFIELD_CORS_ORIGINS` | Independent exact HTTPS origin lists, default empty. CORS is scoped to `/api/` and excludes browser credentials. Cookies are host-only, Secure, HttpOnly and SameSite=Lax. |
| `GREENFIELD_HSTS_SUBDOMAINS`, `GREENFIELD_HSTS_PRELOAD` | Optional 0/1 flags, default 0. HSTS for the serving host is one year. Enable extension to other hostnames only once their TLS and ownership are verified. Preload also requires subdomain coverage. |

The published allauth 65.23.1 package includes the account, social, headless, MFA and OIDC dependencies selected for the rewrite. The DJ-06E qualification script builds and verifies a separately versioned allauth wheel in a disposable virtual environment. Its one-way recovery provider is confined to the MFA test profile. [Version, build and rollback](../docs/dj-06e/REVIEW_PACKET.md)

The account rate-limit configuration includes failed logins per key and IP and recovery requests per key and IP. Account and issuer routes remain assigned to DJ-06. An SMTP outage affects mail delivery. A rate-cache outage must deny authentication work that requires abuse protection.

## Capacity and diagnostics

The PostgreSQL budget counts rolling replacement capacity as `2 × WEB_REPLICAS × WEB_WORKERS × DB_POOL_SIZE + DB_RESERVED`. Set the `GREENFIELD_` variables to the actual rollout geometry before scaling. Defaults are 1 replica, 2 Gunicorn processes, 2 connections per process and 5 reserved, or 13 against a budget of 30. The reserve covers one migration and operator capacity. Ordinary workers and the scheduler have no pool. Web threads default to 2. Pool checkout waits up to 2 seconds with eight queued requests, idle connections expire after 60 seconds, and connection setup times out after 3 seconds. SQL statement limits are 5 seconds for web and 120 seconds for migrations. The lock and idle-transaction limits are 2 and 15 seconds.

Django keeps one rate-cache backend per web thread. Each pool permits 8 connections by default, with one-second connect and read timeouts. Startup validates the rolling total across replicas, processes and threads plus 4 operator connections against `GREENFIELD_CACHE_CLIENT_BUDGET` (96 by default). Configure `GREENFIELD_CACHE_POOL_SIZE`, `GREENFIELD_WEB_PORT`, `GREENFIELD_WEB_THREADS`, `GREENFIELD_WORKER_CONCURRENCY` and `GREENFIELD_HEARTBEAT_SECONDS` as needed. Celery bounds the broker pool at 2, transport connections at 8 and socket operations at 2 seconds. Publish retries are bounded, the visibility timeout is 60 seconds and health pulses expire after one interval. Local Valkey services cap memory at 48 MiB and clients at 96, use no eviction and hold no authoritative business data. Provision private managed services with equivalent limits sized to all replicas.

Use `python -m config.runtime check-web` inside the web role or `check-broker` inside a jobs role. They emit JSON component booleans and exit 1 on dependency failure. Public probes return only a status. A SQL privilege failure, missing table or exhausted rate cache makes web readiness return 503. Liveness stays available. Correct the failed component, then rerun the role check and readiness before returning traffic.

HTTP responses include UUID request and correlation IDs. Valid incoming IDs are retained and malformed ones replaced. Application JSON logs contain a bounded event, severity, time, component and applicable IDs, status or duration. Broker publications propagate correlation in a header. Raw headers, query strings, exception messages and task arguments are excluded. Restrict logs and credentials by role. Use transport and database metrics for pool waits, queue age, dependency outages and saturation. Fleet alerts, production IaC, backups, provider qualification and measured SLOs retain their later programme gates.

DJ-03 introduces no application tables or data migration. To roll back a deployment, stop the new jobs processes, restore the earlier image and its matching environment, and verify its probes before routing traffic. Retain PostgreSQL. The shared rate cache and broker contain ephemeral counters and health pulses.

## Durable event processes

The `events` image profile runs the PostgreSQL outbox dispatcher with a separate Broka interpreter. Subscribers use a dedicated consumer group and scoped broker identity. [Event runtime, grants and recovery](../docs/dj-05/OPERATIONS.md)
