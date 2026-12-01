# Durable events

Django owns the committed event intent and subscriber receipts in PostgreSQL. Broka carries the approved v1 Protobuf frame through a Valkey/Redis stream. The dispatcher can publish twice when the broker accepts a frame and the database acknowledgement is lost. Subscribers therefore commit each business effect and its receipt in one transaction. [Wire contract](../../contracts/v1/README.md) · [Implementation](../../src/domains/events)

## Publish and consume

A producing service calls `domains.events.outbox.enqueue(event, route)` **inside the same `transaction.atomic()` block as the product write**. The domain supplies the stable event UUID, aggregate UUID and next positive stream sequence. The first published sequence is 1. A retry inside the retention window returns the existing record for an identical frame. Conflicting event identities, sequence gaps and reusing a sequence with new content fail. A local writer must know every field it originates in durable storage. Readers accept approved additive wire changes. DJ-06H owns changes to accounts and their lifecycle producer.

An ordering scope comprises producer, tenant (or global), aggregate type and aggregate ID. The database enforces both the per-mailbox event identity and the scoped sequence, including global events with a null tenant. Its stream cursor serializes sequence allocation or acceptance. An outbox dispatcher claims one ready record using PostgreSQL row locks and `SKIP LOCKED`. Earlier unresolved events block the same stream. Independent streams can advance concurrently. Publishing happens after the lease transaction commits. A completion must present the unexpired lease token.

A subscriber binds one stable group to one transactional handler. A concrete subscriber can poll the following entry point inside its own bounded process loop. The handler receives the validated event and performs its domain writes on the default Django connection. External I/O belongs outside that transaction. Issue new durable effects by appending another outbox record in it.

~~~python
from domains.events.inbox import consume_one
from integrations.broka import configured_reader

# Construct once at process startup. apply_event is the owning domain's synchronous handler.
reader = configured_reader(subscription)
await consume_one(reader.subscription, reader.route, reader, apply_event)
~~~

The reader stages an authenticated envelope durably. A separate short transaction leases it and increments the attempt count before calling the handler. The handler's writes, stream checkpoint and completed receipt commit together. Acknowledgement follows that commit or the durable quarantine decision. Concurrent redeliveries see the existing receipt. A process failure can leave a pending broker entry or database lease. The next poll recovers eligible local work and uses `XAUTOCLAIM` to recover abandoned broker entries. A missing predecessor delays application. A failed handler rolls back partial effects. Subscribers must retain their own durable semantic uniqueness for business facts such as grants or accepted output revisions.

## Configure one route per process

| Setting | Meaning |
|---|---|
| `GREENFIELD_EVENT_MODE` | `publish` for a dispatcher, `consume` for a subscriber |
| `GREENFIELD_EVENT_PRODUCER`, `GREENFIELD_EVENT_AUDIENCE` | Exact workload pair from the v1 registry, such as `django.identity` and `identity.lifecycle` |
| `GREENFIELD_EVENT_TENANT` | Canonical tenant UUID. Use `global` for the identity lifecycle stream. |
| `GREENFIELD_EVENT_PUBLISH_URL_FILE` or `GREENFIELD_EVENT_CONSUME_URL_FILE` | A secret containing the authenticated broker URL for that role. Production requires `rediss`, a named ACL user, a password and a database index. |
| `GREENFIELD_CA_FILE` | CA bundle for verified TLS and hostname checks |
| `GREENFIELD_EVENT_SUBSCRIPTION` | Stable consumer group for a required consume port. The group passed to the reader and the application receipt must match. |
| `GREENFIELD_REQUIRED_SERVICE_PORTS` | Include `events` in a deployment that requires this binding at startup. |
| `GREENFIELD_DB_*` | Login restricted to the tables and operations for this process. Reserve connections within the deployment-wide PostgreSQL budget. |

The physical key is `nutmegs.v1:<producer>:<audience>:<tenant-or-global>`. Each writer ACL must permit `XADD` only on its own stream. Use distinct read credentials limited to `XGROUP CREATE`, `XREADGROUP`, `XAUTOCLAIM` and `XACK` on that key. Allow necessary connection negotiation and health checks. The verified connection, ACL and fixed route establish the producer and ownership scope. The application ignores producer claims in broker headers. Disable the default broker user and restrict administrative access. For production, use a separately provisioned persistent broker with append-only persistence, the required fsync policy and `noeviction`. Size and monitor disk and replicas. The real integration fixture uses `appendfsync always` and a restart with existing data. Managed hosting and failover remain DJ-24/25 gates.

The isolated environment loads the published Broka 0.0.2 `RedisEngine` explicitly in Streams mode. A bounded child process has only the route's broker credential and receives the original frame over private stdin. An accepted `EnginePublishResult` contains the stream entry ID. Django's reader uses the same engine's stream layout with bounded group polling and an explicit post-commit acknowledgement. This choice allows a callback to fail or be interrupted without re-enqueuing a new broker entry. The Django 5.2.19 application and the isolated transport have separate hash-locked environments. Broka's Django ≥6.1 dependency, engine discovery and optional Kafka/RabbitMQ machinery stay outside the app interpreter. Existing Celery workers continue their DJ-03 heartbeat role. [Broka lock](../../src/event_transport/uv.lock) · [Pinned artifact evidence](../../contracts/v1/PROVIDERS.md)

From `src/`, install or build the dispatcher with the following commands. Supply the scoped DB and broker credentials before running the dispatcher. The one-shot result reports whether a dispatch was attempted. Inspection reports its recorded outcome. The events image starts the continuous dispatcher by default. It responds to termination between bounded publishes.

~~~sh
uv sync --locked --group jobs
uv sync --project event_transport --locked --no-dev
docker build --build-arg PROFILE=events -t nutmegs-events:review .
DJANGO_SETTINGS_MODULE=config.settings.events uv run --locked python manage.py dispatch_events --once
~~~

## Inspect, replay and retain

Use an individually authenticated PostgreSQL operator login. Provision its credentials through the normal secret manager and verified TLS. The SQL function resolves `session_user` itself. It checks actual membership of `nm_event_inspect_<scope>` or `nm_event_replay_<scope>`. The suffix is the tenant UUID without hyphens or the literal `global`. Grant per scope and action. Superuser and role-administration logins are excluded from this operator path.

The schema writer owns the security-definer function and tables. Public execution is revoked. For example, the database administrator can grant a pre-existing named operator inspection of global event metadata with the following grants. Use separate replay authorization. The database login needs schema USAGE and function EXECUTE, with no direct table DML, table reads or inherited application role. Restrict audit row mutation to the function owner and the retention job. Event runtime logins only need their relevant delivery tables and sequences.

~~~sql
CREATE ROLE nm_event_inspect_global NOLOGIN;
GRANT USAGE ON SCHEMA public TO nm_event_inspect_global;
GRANT EXECUTE ON FUNCTION public.nutmegs_event_operation(text,uuid,uuid,text,integer)
    TO nm_event_inspect_global;
GRANT nm_event_inspect_global TO named_event_operator;
~~~

Use `DJANGO_SETTINGS_MODULE=config.settings.events` and the operator's own database credential for the first two commands. Inspection returns up to 100 metadata rows plus scoped pending, leased, dead, expired-lease and oldest-unresolved figures. It excludes message bodies and hashes. Replay can reset an eligible dead record in the authorized scope. The original identity, frame, destination and order are retained. The usual deadline and lease checks apply again. Denial, inspection, successful replay and ineligible replay leave an audit entry. The third command runs one bounded cleanup batch using the separate retention role.

~~~sh
python manage.py event_ops inspect --tenant global --limit 25
python manage.py event_ops replay --tenant global --record "$record_id" --reason dependency-restored
python manage.py prune_events
~~~

- Both sides use 30-second leases and at most five attempts per authorized cycle. Retries use exponential jitter with an absolute 60-second cap. Persistent failure or a sequence gap becomes a dead letter. Restore the missing dependency or predecessor before replay. A later event cannot bypass a blocked predecessor. Expired jobs and invalid input require reconciliation by the owning domain.
- An operator can replay retriable dead records for the approved reasons `dependency-restored`, `sequence-restored` and `handler-repaired`. Unadmitted or unauthorized input leaves only its SHA-256 digest, trusted route, safe reason and timestamp in quarantine. The subscriber stores reviewed fields for replay plus the original frame digest for identity comparison. Durable records, logs and operator output exclude byte-transfer credentials and user tokens.
- Completed receipts are retained for seven days after settlement. The monotonic stream high-water mark survives pruning. Accepted inbox dead-letter frames are redacted after seven days from settlement. Keep unresolved outbound intents available for operator recovery through a prolonged outage. Investigate held work before erasure or retirement of a stream. Retain hash-only quarantine evidence for 30 days and operator audit for 365 days. Cleanup handles 500 rows per class per invocation by default. Schedule recurring batches with a restricted maintenance job.
- Broker stream retention is a separate operator responsibility. Trim a stream only below the oldest safe entry for **every** required group, after pending recovery, replay and backup requirements are met. Creating a new group reads from the retained beginning. Rebuild from authoritative domain state when adding a subscriber beyond the replay horizon. Alert on queue age, growing pending/dead counts, disk pressure and expired leases. DJ-25 owns production thresholds and retention/restore drills.
