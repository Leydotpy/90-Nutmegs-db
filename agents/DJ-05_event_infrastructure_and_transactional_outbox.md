# DJ-05 — Event infrastructure and transactional outbox

**Prerequisites:** DJ-04 (human APPROVED).  
**Historical requirements:** SF-17, SF-21, SF-27; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Implement durable outbox and inbox/dedupe records with event IDs, ordering scope, schema versions and tenant/domain references. Publish committed changes only; use bounded retries with jitter, leases, dead letter, replay and retention. Use Broka adapter where supported; keep Celery for lightweight application tasks only if justified. Enforce idempotent consumer updates with transaction and uniqueness constraints; document at-least-once delivery, ordering limits and recovery. Provide operator inspection/replay with authorisation and audit.


Support durable identity lifecycle event delivery and idempotent consumers without secrets or unnecessary PII; actual account lifecycle producer belongs to DJ-06H.

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Rollback produces no event; duplicate, delayed, reordered and poison events exercised; broker outage recovers without lost committed events; PostgreSQL concurrent dispatch tests and no private payload leaks.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
