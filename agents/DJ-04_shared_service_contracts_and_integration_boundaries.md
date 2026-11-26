# DJ-04 — Shared service contracts and integration boundaries

**Prerequisites:** DJ-01, DJ-02, DJ-03 (human APPROVED).  
**Historical requirements:** SF-03, SF-13, SF-15, SF-17, SF-18, SF-40; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Inventory actual Broka, pycflare and JRTC capabilities; document pinned refs or unresolved features. Define provider-neutral ports, Protobuf versioning strategy, event envelope, job submission/cancellation/status/result, capability negotiation, timeout and error semantics. Establish API contracts in contracts/ with generated artifacts and compatibility tests; define transport-independent fake implementations, strict production wiring and a version registry. Use asynchronous events for long-running work, RPC for bounded control queries when justified. No invented external SDK APIs or deployed endpoints; no Rust implementation in Django.


Define user identity lifecycle event contract and separate machine auth; review `contracts/IDENTITY_CLIENT_CONTRACT.md`, immutable subject and API audience/client boundaries. Do not implement a competing token issuer; DJ-06D owns qualification.

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Schema and sample messages validate; incompatible changes fail contract checks; fake implementations are test/dev-only; missing production adapters fail closed; service owners and credentials documented.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
