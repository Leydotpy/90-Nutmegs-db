# DJ-01 — Target architecture and domain modelling

**Prerequisites:** DJ-00 (human APPROVED).  
**Historical requirements:** SF-00, SF-04, SF-06, SF-20; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Produce bounded-context map, model ownership matrix, ER diagrams, module dependency rules and ADRs for identity/IDs, URL versioning, tenancy, soft deletion, lifecycle transitions, money/time, storage and asynchronous jobs. Model show/season/episode, football and commercial relationships without copying legacy classes. Identify frontend compatibility and migration implications; choose new runtime versions after verifying compatibility and support. Specify data classification, audit and retention policies, error format, pagination and concurrency conventions. Approve service boundaries and non-goals before scaffolding.


Approve native identity ADR and threat model using `docs/IDENTITY_ARCHITECTURE.md`: stable UUID, email uniqueness and custom user schema before bootstrap; central issuer/host, client resource binding, session and MFA policy, provider and migration strategy. No Clerk runtime. Select OIDC qualification criteria and preserve blocker/fallback policy.

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Every canonical concept has one owner; no cyclic dependency; security and migration tradeoffs explicit; ADRs approved; new vs legacy paths isolated.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
