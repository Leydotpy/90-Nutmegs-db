# Proposed shared contract requirements (DJ-04)

The DJ-04 review candidate, checked-in schema, fixtures and provider inventory are available in the [v1 service contract](v1/README.md).

This file is a design brief, not an approved wire schema or generated SDK. External owners must review before publication. Select a versioned Protobuf package namespace; document codegen, compatibility and contract fixture ownership. No Django ORM classes in transport contracts.

## Event envelope
Required conceptual fields: event_id (unique), type, schema_version, occurred_at UTC, producer, correlation_id, causation_id (optional), aggregate_type/id, aggregate_version or sequence where ordering matters, tenant/ownership scope where necessary, payload. Trace context is not an auth credential. Avoid PII, credentials, raw bytes and presigned URLs in durable event payloads. Use authenticated producer/consumer identities, topic ACLs and transport encryption. Reject malformed/unknown critical messages to quarantine; forward compatible additions allowed; never reuse Protobuf field numbers. Define retention and replay authorization.

## Processing request and result
| Request fields | Result fields |
|---|---|
| job_id, idempotency_key, operation, schema_version | job_id, attempt_id, event_id, status, schema_version |
| asset_id and immutable asset version, input object reference | output references, content hashes, media metadata |
| approved operation profile, validated options, tenant scope | operation/version, progress or failure category, safe detail |
| deadline, attempt, correlation_id, capability requirement | retryable flag, completed_at, correlation_id |

Use approved operation enums and bounded options; no arbitrary shell instructions, URLs or paths. Workers get least privilege scoped input/output credentials through an approved secure mechanism, not permanent credentials in messages. Define states: queued, dispatching, accepted/running, succeeded, failed, cancel_requested, cancelled, expired (refine by ADR). Job aggregate/version controls transitions; attempt leases prevent stale result acceptance. Successful result means validated outputs and atomic application, not merely worker completion. Late results quarantined/cleaned subject to retention. Distinguish retryable transport failure from terminal bad input. Cancellation is best effort until acknowledged. Deadlines and retries bounded, with jitter, DLQ and operator reconciliation.

## Service capabilities
- Audio: probe, conversion/normalisation, extraction, waveform, segmentation and mixing; immutable output asset refs.
- Video: probe, variants/encoding, segmentation, thumbnails/composition; coordinate managed Cloudflare Stream vs self-hosted transforms, not duplicate ownership.
- Image: resize, optimise, render quote cards; managed Images where suitable.
- Transcription: timestamped segments/speaker labels/language, confidence and provenance; translation/AI separate operations.
- AI: summarise, translate, assist editorial, entity extraction; source revisions, provenance/model version, human approval gate.
- Recommendation/search: eligible IDs, query scope, result IDs/scores/citations, model/index version; Django rechecks entitlement before exposure.
- Live: create/update scheduled broadcast reference, authorised admission/playback, promotion/demotion, operational lifecycle events and recording completion; no SDP/ICE through Django.
- Storage: upload intent, verify metadata, sign protected delivery, reconcile, delete; Python uses pycflare where supported.

## Protocol and tests
Async event/job exchange for lengthy work; bounded RPC only for immediate control/query with deadlines, auth, explicit errors, backpressure and retry policies. At-least-once semantics; idempotent handler, not assumed exactly-once. Define ordering scope and reconciliation for gaps; no global ordering claim. Check duplicate/reordered/late events, failure/retry, schema evolution, cancellation, auth, invalid ownership, quota and unavailable providers. Contract tests use fixture payloads/fake servers initially; real service qualification in DJ-24. Record supported capabilities/version per deployed worker; production must reject missing mandatory capability.

## Identity and authentication boundary
See `IDENTITY_CLIENT_CONTRACT.md` for three-client OIDC and BFF flows. Use immutable domain user IDs (not email/Clerk subjects) in application events; do not distribute passwords, codes, cookies, bearer or refresh tokens, social tokens or signing keys. Authenticate machine identities separately with scoped service credentials. Identity lifecycle events contain minimum necessary state and version; consumers apply idempotently. DJ-04 defines these contracts, DJ-05 outbox/inbox, DJ-06H lifecycle producer. No token issuer implementation in general service contracts.
