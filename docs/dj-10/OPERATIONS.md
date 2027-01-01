# Media processing operations

Django owns the plan, authorization, attempts, cancellation, acceptance and withdrawal. The [media owner](../dj-09/STORAGE.md) verifies bytes and manages private revisions and removals. Workers execute approved operations outside the Django runtime. No worker needs a Django database credential. This is an internal application interface with **production activation disabled**.

## Plan and inspect

1. Use [`config.media.media_editor`](../../src/config/media.py) with a live privileged proof. [`commands.plan`](../../src/domains/processing/commands.py) accepts this trusted editor, the exact show or episode `Target`, a DJ-09 version UUID, an ordered tuple of `Step` values and a nonzero retry UUID. The input must be a registered ready master under the platform tenant and that target. The actor, tenant and complete request determine retry identity. Changed commands conflict. The caller cannot submit a URL, executable, raw bytes, credentials or a provider key.
2. The transaction creates one `Workflow` and its jobs. A step's `after` tuple contains distinct zero-based indices of earlier steps. Each step uses the same immutable input. These edges order work, they do not route arbitrary outputs into another job. An operation may occur once per workflow. At least one step is required and required work cannot depend on an optional step. A failed prerequisite blocks its dependants. Independent siblings may proceed.
3. [`selectors.recent` and `report`](../../src/domains/processing/selectors.py) require a fresh editor and a current target. Page by the last `(created_at, UUID)` pair, up to 25 workflows. Reports show the source, deadline, correlation UUID, terminal step count, per-step state and attempt history including safe failure codes and build UUIDs. A report exposes an output version only for a successful attempt with both revisions still ready. The historical outcome survives withdrawal. No report issues a storage credential or grants publication rights.
4. Use `commands.cancel` for a scoped, idempotent cancellation. The workflow retains the cancelling actor and time. `reconcile.recover` schedules a fresh check under current authorization. It cannot override an attempt deadline, jitter delay, withdrawal or terminal result.

### Allowed v1 profiles

| Verified master | Operation | Private output kind and role |
|---|---|---|
| Audio | `AUDIO_NORMALISE` | Audio rendition |
| Audio | `AUDIO_WAVEFORM` | JSON document waveform |
| Video | `AUDIO_EXTRACT` | Audio rendition |
| Video | `VIDEO_ENCODE` | Video rendition |
| Video | `VIDEO_THUMBNAIL` | Image artwork |
| Image | `IMAGE_RESIZE`, `IMAGE_OPTIMISE` | Image artwork |

Each profile accepts one verified artifact. Separate jobs allow a required rendition to succeed while a waveform fails. The report shows `PARTIAL` once required work succeeds and an optional step fails. A required failure yields `FAILED`. A workflow with outstanding work is `PENDING` or `CANCELLING`. Steps and attempts carry the granular progress supported by v1. A processor snapshot alone cannot supply a result.

## Dispatch and recovery

[`reconcile.sweep`](../../src/domains/processing/reconcile.py) is the bounded scheduler function. Supply a qualified control transport, run outside a database transaction and let a scheduler invoke subsequent passes. The local tests supply a transport double. This change installs no scheduler, production adapter or network endpoint.

- Check due workflows in stable order, five by default and ten at most per call. Also inspect withdrawn inputs even if their jobs already succeeded. The scheduler invokes the approved `ServiceControl.Inspect` with a two-second deadline outside the write transaction. A verified response must match service, audience, request, tenant and profile. Missing capabilities or an outage leave queued work observable with a reason. Inspecting active work may advance `DISPATCHED` to `ACCEPTED` or `RUNNING`. A terminal snapshot leaves `AWAITING_RESULT` until the event arrives.
- Lock the workflow and input again after I/O. Verify prerequisites, cancellation, quota and timing before dispatch. `DISPATCHED` means a durable request exists. Delivery is a separate DJ-05 fact. Commit the lease and `processing.job.submitted` together. Use `django.jobs` to the operation's `processor.audio`, `processor.video` or `processor.image` route. The workflow UUID is the correlation, the job UUID is the stable idempotency key and the attempt UUID is a fresh lease. A submission contains one DJ-04 `ObjectRevision`. Only the exact scoped storage mapping may be resolved.
- [DJ-05 dispatch](../dj-05/OPERATIONS.md) publishes outside the transaction. A crash before settlement can repeat the identical frame. Check the original outbox event and the authenticated receipt before redriving. A result which races settlement stays retryable. DJ-05 preserves the original event ID and stream position. An unresolved or dead submission at lease expiry yields `OUTBOX_UNRESOLVED`. A new submission cannot bypass a dead predecessor.
- A cancellation of queued work closes it locally. Active cancellation appends `processing.job.cancel_requested` on the same job stream with the next sequence and the original submission as its cause. The processor may complete an already staged output until it accepts cancellation. An accepted cancellation, expired lease or withdrawn source prevents revival. An unanswered cancellation closes at lease expiry. Cancellation never creates a retry.

### Development operating limits

These are conservative local defaults in [limits.py](../../src/domains/processing/limits.py), subject to measurement and review at DJ-25.

| Resource | Limit and behavior |
|---|---|
| New plans | 12 per rolling minute. Up to 64 unfinished jobs. Reject overflow with `Busy`. An authorized exact retry returns the prior workflow. |
| Attempts | Eight active, 24 new per rolling minute. Reserve the last slot and rate unit for required work. Defer excess work with `OVER_CAPACITY`. A PostgreSQL transaction advisory lock serializes the platform tenant's counts and writes. |
| Time | One-hour default workflow, 24-hour hard ceiling. Each attempt gets at most ten minutes or the remaining budget. Normal polling interval is 15 seconds. |
| Retry | At most five execution attempts. A result marked `UNAVAILABLE` or `OVER_CAPACITY` or an elapsed delivered lease can schedule a fresh attempt. Delay is uniformly jittered from one second to two raised to the previous attempt number in seconds. Bound retries by the absolute deadline. A worker-reported permanent failure requires correction. |
| Cleanup | A sweep revisits up to ten abandoned private allocations in addition to due workflows. DJ-09 owns expiry, holds, grace and verified physical removal. |

## Verify an output

1. After encoding, the trusted Django-side staging operation `reserve_output` requires the initiating editor, target, workflow and current attempt. Supply a bounded content type, size, digest and configured storage adapter. The profile fixes kind and role. Django generates a fresh private derivative under the exact source, records the destination once and preserves its DJ-09 retry key. Repeating the reservation with different metadata fails. This internal handoff confers no worker access to the database or staff session.
2. Use DJ-09 `issue` and `finalise` for the reserved intent. Transfer directly to private storage. Independent inspection runs outside database transactions and must establish clean private bytes, immutable generation, format, byte count and SHA-256 before media can register the revision. A claimed checksum, ETag or webhook alone is insufficient. The storage receipt and variant remain immutable. Registration does not itself complete a job.
3. Run [`results.consume`](../../src/domains/processing/results.py) on the approved tenant route for each processor. The `processing-results` subscription receives `processing.attempt.finished` from a transport-authenticated `job.result` peer targeting `django.jobs`. Never derive the peer from the payload. Each attempt has its own result stream with terminal sequence 1. DJ-05 stages the receipt, enforces identity and ordering, and commits the handler's changes and applied receipt together before acknowledging.
4. Under the workflow and revision locks, match the actual outbox request, tenant, operation, profile, attempt UUID and number, correlation, causation, input and deadline. Recheck the destination, parent, scope, owner, role, kind, private access, size, SHA-256 and optional duration against the independent registration. Success binds the attempt immutably to its verified version and the worker build, completion and result IDs. The accepted manifest is this unique binding plus DJ-09's immutable facts. There is no second mutable copy of storage metadata. Bad or stale frames cannot redirect cleanup to a worker-selected object.
5. Exact redelivery has one effect. Investigate conflicts through DJ-05 quarantine and dead records. A transient missing registration can recover on delivery retry. If the receipt exhausts retries, inspect the attempt, scope, deadline and provider evidence before authorizing any replay. Preserve the authenticated frame. Never edit a receipt, timestamp, sequence, output hash or job row to make a replay pass.

## Removal and incidents

- **Withdrawal wins.** A locked withdrawn input causes a workflow tombstone, closes remaining work and retires only reserved outputs. A late result observed at that boundary records a quarantine digest. A result already applied remains historical. A withdrawn input immediately suppresses the report's output reference, and the next sweep retires previously accepted derivatives.
- **Allocation in progress.** A cancellation can race provider issuance or verification. Skip locked output rows to avoid taking the media locks in reverse order. Revisit terminal attempts on a later sweep. DJ-09 expires unfinished issuance and enforces a minimum 24-hour grace after the later of grant expiry or retirement. Run DJ-09 maintenance with the correct namespace. A hold or surviving child blocks physical deletion. Retain immutable evidence and confirm the generation before removal. Unregistered scratch data belongs to the worker's isolated, expiring storage.
- **Outage or saturation.** Inspect `selectors.pressure()` for active, queued, oldest queued, saturated and failed or expired jobs. Compare with outbox age and lease failures, per-attempt timing, result lag and the media removal backlog. Pause admission if backlog grows. Restore the qualified service and credentials, then request a fresh pass. Only an authorized DJ-05 operator may replay a recoverable dead record under the original scope and an audited reason. Follow [operator procedures](../dj-05/OPERATIONS.md). A corrected terminal request needs a new authorized plan after checking for surviving artifacts. Never reset a closed attempt.
- **Rollback.** Disable new submissions and capability grants, drain or cancel leases, reconcile authenticated results and private outputs, then stop the scheduler and consumers. Restore the previous application with the additive tables retained. Preserve stream cursors and deduplication evidence. Empty local schemas may reverse. A populated reverse raises an error. Restore from a verified coordinated backup if data repair is required.

## External evidence still required

No service port, worker, staging protocol extension or production storage binding is enabled here. Real integration must establish workload credentials and ACLs, the secure handoff from a worker to the Django-owned reservation, scoped write-once storage access, independent attestation, idempotent execution, authenticated completion, quota behavior and abandoned-object removal. The v1 event carries no adjustable options or cost field. Keep cost and scratch-byte measurements with the processor and operator evidence. Any new wire field or authority requires separate owner and human review. Keep operational logs redacted and bounded under [ADR 0004](../adr/0004-data-lifecycle.md). DJ-24 owns real end-to-end evidence, DJ-25 measures capacity and rehearses failure and recovery, and DJ-26 controls release.
