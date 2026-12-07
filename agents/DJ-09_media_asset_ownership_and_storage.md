# DJ-09 — Media asset ownership and storage

**Prerequisites:** DJ-04, DJ-06, DJ-07 (human APPROVED).  
**Historical requirements:** SF-13, SF-14, SF-23; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Build asset and variant metadata, ownership, classification, storage object references and lifecycle state. Integrate Cloudflare R2/Images/Stream via pycflare adapter only on Python side; verify actual SDK support, record gaps. Direct signed upload intents with scoped TTL, size/type constraints, checksum verification, finalisation and quarantine; never trust claimed MIME or client provider ID. Separate public/private delivery; issue short-lived signed access only through entitlement policy; pending until DJ-12 for protected delivery. Avoid proxying large files and local durable storage. Reconciliation and deletion safeguards.

## Ecosystem scope

Separate a tenant-bound upload intent, the immutable object revision, and verified asset registration. Check an independently evidenced checksum and byte count. An R2 ETag alone cannot establish SHA-256. Test foreign object references, forged callbacks, expired grants and protected delivery denial. Python control uses qualified pycflare operations. Direct Rust uploads under EC-ADR-15 require separate review. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A2](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A2.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Upload/finalise retry idempotency; forged callback and foreign asset denied; quarantine and checksum mismatch; storage adapter tests; no production public access to private media; protected signing remains disabled pending policy.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
