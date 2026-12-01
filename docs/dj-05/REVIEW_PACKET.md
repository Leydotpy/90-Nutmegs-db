# DJ-05 review packet

**READY_FOR_REVIEW · Event infrastructure and transactional outbox · 1 December 2026.** The reviewer approved DJ-04 on 30 November. DJ-05 then started on `rewrite/django-greenfield` from `06ec0675973a010d124a12ca21308d15d8051555`. The implementation under review is `dad86054f821d546d5c21605b1c6da1d8594d52f`. [Implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/06ec0675973a010d124a12ca21308d15d8051555...dad86054f821d546d5c21605b1c6da1d8594d52f) · [DJ-05 brief](../../agents/DJ-05_event_infrastructure_and_transactional_outbox.md)

## Ownership and scope

Django owns committed event intents, subscriber receipts, sequence positions, quarantine and operator audit. A producer appends inside its domain transaction. A subscriber supplies a synchronous handler whose database writes commit with its receipt and sequence position. Broka publishes the v1 binary frame to Valkey Streams. The consumer acknowledges a delivery after the corresponding database decision commits. Ordering applies per producer, tenant, aggregate type and aggregate ID. The design follows the mapped SF-17, SF-21 and SF-27 requirements and the approved data lifecycle, media/jobs and identity decisions. [Domain implementation](../../src/domains/events) · [Transport](../../src/integrations/broka.py) · [Historical crosswalk](../TRACEABILITY.md) · [Architecture](../ARCHITECTURE.md)

## Acceptance evidence

| Criterion | What the checks established |
|---|---|
| Rollback publishes nothing | A separate PostgreSQL connection could not claim an uncommitted event. Rolling back removed the domain write, event and sequence position. After commit, an identical append reused the record and a dispatcher could claim it. [Transaction tests](../../src/tests/test_events.py) |
| Concurrent dispatch and ordering | Four concurrent appends of one event returned the same record. Six dispatchers claimed four eligible aggregates exactly once in that round. Holding a row lock on one stream allowed another stream to progress. An unresolved predecessor held back its successor, and an expired lease could not settle a later attempt. [Concurrency tests](../../src/tests/test_events.py) |
| Duplicate, delayed, reordered and poison input | The subscriber received sequence 2 before 1, delayed its effect, and applied each once in order. Concurrent duplicate deliveries produced one effect. A handler failure rolled back its partial write. Invalid bytes, conflicting identities and a foreign workload produced quarantine evidence. An expired job never reached the publisher. [Inbox tests](../../src/tests/test_events.py) |
| Broker outage and recovery | A committed identity event survived a broker outage. The publisher then lost its database acknowledgement after a successful stream append and published the same event again. After a persistent broker restart and expiry of a reader lease, another reader reclaimed the original entry. Two stream deliveries produced one business write and one completed subscriber receipt. [Real broker test](../../src/tests/test_event_transport.py) |
| Privacy, access and replay | A poison frame left a digest and safe metadata. A local writer rejected an unknown private field. A subscriber retained reviewed fields and matched duplicates against the original digest. A password-authenticated operator could inspect its assigned tenant, with replay denied until separately granted. Wrong-scope and ineligible replays were audited. Inspection excluded bodies and hashes. [Access and privacy tests](../../src/tests/test_events.py) · [Authorization function](../../src/domains/events/migrations/0002_operator_access.py) |
| Recovery limits and retention | Five attempts, jittered backoff and 30-second leases bound automatic retries. A dead predecessor requires reconciliation and, where eligible, scoped replay. Pruning settled receipts preserved the stream checkpoint. Unresolved outbound intents survived cleanup, while old dead inbox frames and expired quarantine evidence were removed. [Retention implementation](../../src/domains/events/records.py) · [Operations and replay](OPERATIONS.md) |

## Verification

| Command or check | Result |
|---|---|
| `src/scripts/check.sh` on a clean detached checkout of the implementation | Exit 0. CPython 3.14.8, an empty PostgreSQL 17.12 database and Valkey 8.1.12. All 60 tests passed, with 77% total statement coverage. Ruff, mypy over 51 source files, dependency consistency, clean migrations and drift, Protobuf compatibility against the base commit, generated OpenAPI comparison, both hash-locked dependency advisory scans and the scoped secret scan passed. |
| `python manage.py migrate events zero --noinput`, `python manage.py migrate events --noinput`, `python manage.py migrate --check` | Each exited 0 on the disposable database. Both event migrations reversed and reapplied. |
| `python3 docs/dj-00/verify.py`, `python3 docs/dj-01/verify.py`, `git diff --check 06ec067..dad8605`, `docker compose -f src/compose.yaml --profile jobs --env-file src/.env.example config --quiet` | Each exited 0. The historical inventories and architecture cross-checks passed. |
| GitHub Actions on `dad8605` | Passed. All 60 tests ran in 52.402 seconds. The runner built the web, worker and events images, verified the two interpreters in the events image, and passed the TLS, role isolation, dependency outage, recovery and shutdown smoke checks. [Hosted run and logs](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46619204683) |

The transport test used the published Broka 0.0.2 Redis engine, verified TLS, distinct stream ACLs and a real Valkey process with append-only persistence and synchronous fsync. The clean checkout used a native Valkey binary. The default CI fixture runs the same broker version in Docker. Focused retry, poison and handler tests used a test-only memory transport to control delivery order and failures. Broka requires Django ≥6.1, so the events image runs its publisher in a separately locked interpreter with Django 6.1.3. The application remains on its approved Django 5.2.19 runtime. [Transport lock](../../src/event_transport/uv.lock) · [Provider evidence](../../contracts/v1/PROVIDERS.md)

The first hosted build found a missing Dockerfile line continuation. The correction passed `docker build --check --build-arg PROFILE=events .` locally. The full local image build exhausted the workspace disk. The hosted runner completed all three full image builds on the corrected commit. [Correction](https://github.com/Leydotpy/90-Nutmegs-db/commit/dad86054f821d546d5c21605b1c6da1d8594d52f)

## Reviewer verification

1. Use the implementation commit or its published handoff on `rewrite/django-greenfield`. On a machine with Docker Compose and uv 0.12.23, run the following commands against a dedicated local checkout. The full check creates a throwaway TLS broker for the failure and recovery test.

   ~~~sh
   cd src
   cp -n .env.example .env
   docker compose --profile jobs up -d --wait db cache broker
   uv python install 3.14.8
   uv sync --locked --group jobs
   CONTRACT_BASE_REV=06ec0675973a010d124a12ca21308d15d8051555 \
     uv run --locked --group jobs --env-file .env ./scripts/check.sh
   ~~~

2. To see the individual event cases, rerun them from the same directory after the full check. Look for the PostgreSQL concurrency, operator permission and broker restart cases.

   ~~~sh
   DJANGO_SETTINGS_MODULE=config.settings.test uv run --locked --group jobs --env-file .env \
     python manage.py test tests.test_events tests.test_event_transport -v 2
   docker compose --profile jobs down
   ~~~

3. Inspect the minimum broker ACLs, database operator grants, replay reasons and retention periods. The runbook includes commands for inspecting a backlog and replaying one eligible record. [Operations guide](OPERATIONS.md)

## Migration, rollback and remaining gates

The two migrations add four event-owned tables, their constraints and indexes, and the restricted operator function. Existing domain data needs no backfill. The approved public HTTP and v1 wire schemas retain their published shape. [Migrations](../../src/domains/events/migrations) · [Wire contract](../../contracts/v1/README.md)

For an operational rollback, pause producers, dispatchers and subscribers. Record unresolved intents and pending consumer-group entries, then drain or hold them for recovery. Preserve the database tables, sequence positions and persistent broker data when restoring the prior application image. Reconcile those records before restarting delivery. Reversing the initial migration drops the event tables and is suitable only for an empty disposable database or after a separately approved data disposition.

Delivery is at least once. New subscribers beyond the retention horizon need an authoritative rebuild. DJ-06H owns the account lifecycle producer. Managed broker failover and real external workloads remain for DJ-24. Production load, alert thresholds, retention and restore drills remain for DJ-25. These later gates were outside this run. DJ-06A, the canonical user and Django Auth foundation, is independently READY. DJ-05 awaits human approval.
