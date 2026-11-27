# ADR 0005 · Storage, protected media, jobs and live operations

**Proposed for DJ-01 review · 26 November 2026.**

One missing boundary in the approved reference is the distinction between a completed execution attempt and a usable product asset. Django owns product state, permission, job intent, attempt acceptance and publication. Storage owns bytes. Independent processors own execution. The Media Control Plane owns running sessions, signalling and recording operations. [Historical evidence](../dj-00/AUDIT.md) · [Integration contract brief](../../contracts/CONTRACT_REQUIREMENTS.md)

## Upload and delivery

1. A caller requests an upload intent for a server-authorized owner, media role, type and bounded size. Django creates the asset/revision and intent in a short transaction. Derive tenant, destination and generated object key server-side. Store opaque provider references under one adapter. Python-side Cloudflare operations go through pycflare.
2. After commit, the adapter creates a short-lived direct upload target to private ingress with size/operation limits. The client sends bytes to R2, Images or Stream. A replay of an intent may refresh a still-permitted transfer but cannot claim another object or owner. Track provider creation independently so timeout recovery can reconcile before allocating again.
3. On authenticated callback or explicit finalization, check expected owner, intent, provider event identity, object/version, byte count, detected format and checksum when available. Use provider-specific verification for managed encodings and retain the provenance of the evidence. Unverified assets remain private. Only media promotes a verified input or variant to ready.
4. An authenticated application workflow loads current publication, entitlement and tenant facts. Commerce evaluates the exact action (e.g. preview, stream, download or transcript) and media selects the permitted ready variant. Issue an expiring capability after the DB transaction, recheck authorization/version if state changed during issuance, and return credentials with private cache controls. Preview authorization never supplies a paid master, HLS manifest or premium segment. Recheck HLS key/segment scope. Restrict ranges and downloads to the selected object and action.
5. Initial target for protected URLs is at most five minutes and at most the remaining grant validity. Use shorter scopes for live/admission or preview where the adapter supports them. Resolve the real bounds and revocation behavior at DJ-09/12/21/24. A new issuance can be denied immediately. A previously delivered bearer URL may remain usable until expiry or verified provider-side invalidation. Surface that residual risk in the content policy.

Use immutable versioned keys, distinct public/private delivery and per-role read/write permissions. Hold originals under defined retention and separate source from derivative lineage. On deletion, make access ineligible, tombstone the revision and schedule idempotent provider cleanup. Verify the object/version before deleting it, and reconcile outstanding grants and replicas. If storage cannot verify a mandatory property, leave the operation unavailable and record the gap. Persistent local disk, arbitrary client object keys and passing raw media through Django/broker are outside the design.

## Durable work and result acceptance

```mermaid
sequenceDiagram
    participant D as Django command
    participant P as PostgreSQL
    participant O as Dispatcher
    participant B as Broker
    participant W as Processor
    participant I as Django consumer
    D->>P: Commit job and outbox record together
    O->>P: Lease committed outbox record
    O->>B: Publish stable event and job IDs
    B->>W: Deliver bounded work request
    W->>B: Return attempt and output manifest
    B->>I: Deliver versioned result
    I->>P: Persist receipt and verified state transition atomically
    I-->>B: Acknowledge after commit
```

- Requests identify the job, operation/schema version, tenant, immutable input revision, idempotency key, attempt/lease, correlation, deadline and approved profile. Results identify the same ownership and attempt, output refs/hashes, provenance, status, cost and retryability. Obtain least-privilege storage credentials through a dedicated mechanism. Broker records carry neither raw bytes nor secrets. DJ-04 owns versioned wire contracts and forward/backward compatibility fixtures.
- Use at-least-once delivery. Claim work in a bounded, short transaction, commit the lease, publish outside the transaction, then record dispatch. A crash after publish can cause a duplicate. The consumer verifies producer, scope, event ID and aggregate version. Verify external metadata outside the state transaction. Re-lock the job and recheck lease, revision, owner and output evidence before applying. Commit the inbox receipt, accepted result and downstream outbox record together, then acknowledge. A failed commit remains retryable.
- Job transitions are queued → dispatched → running → succeeded/failed, with cancellation requested → cancelled and a deadline → expired path. Track attempts separately. Timeout can start a fresh attempt under a new lease. Expired holds are reclaimable. An obsolete success cannot revive a cancelled job or change an already accepted revision. Quarantine unexpected references, unknown critical schemas and stale results for reconciliation. Terminal bad inputs require correction before resubmission.
- Bound attempts, backoff with jitter, deadlines, batch size and per-tenant concurrent jobs. Record queue age, lease timeouts, stale/duplicate outcomes, abandoned bytes and cost per operation. A dead-letter record has a sanitized reason, immutable IDs and an operator-owned replay path. Replays reapply normal authorization, deduplication and version checks. Keep receipts through the maximum replay horizon and retain durable semantic uniqueness on accepted outputs and financial effects.
- DJ-05 owns outbox/inbox storage and dispatch. DJ-10 owns work intent and accepted attempts. External processors have no Django DB credentials and cannot publish an episode. A lightweight task library may run a bounded Django command; it does not replace the outbox, broker qualification or independent processing. The exact Broka, pycflare and job APIs require version and real capability evidence.

## Live recording and failure recovery

Django schedules a broadcast linked to a show with tenant, entitlement policy and permitted roles. The media plane accepts authenticated, bounded control commands keyed by broadcast ID and version. Clients establish their actual media/signalling session with that plane. Django keeps a sequenced operational projection. A gap triggers a status reconciliation against the authority; a stale projection cannot confer elevated participation.

A recording-complete event must identify an authenticated source, broadcast, attempt, recording revision and expected storage location. Register only verified bytes through media. A unique recording-to-episode operation can create a draft once. Content owns publication after editorial rights and availability checks. A media-plane outage leaves the schedule and reconciliation status visible to authorized operators. Privileged admission, signing and unverified recording publication fail closed.

DJ-09/10 test missing/late objects, scoped grants, retries, stale attempts, duplicate callbacks and orphan recovery. DJ-21/24 test real admission, outage, repeated recording completion and recovery. DJ-25 measures capacity, latency and cost; DJ-26 approves rollout. A rollback disables new dispatch, drains or expires existing leases, preserves outbox/inbox and reconciles outputs before resuming. Retain original bytes and earlier contract decoders through the compatibility window.
