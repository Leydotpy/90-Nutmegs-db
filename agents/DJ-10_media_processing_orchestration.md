# DJ-10 — Media processing orchestration

**Prerequisites:** DJ-05, DJ-09 (human APPROVED).  
**Historical requirements:** SF-03, SF-14, SF-15, SF-33, SF-34; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Own durable ProcessingJob state, idempotency keys, inputs/outputs, progress, attempts, cancellations, deadlines and reconciliation. Route audio/video/image work through external ports; request operation/profile and immutable asset version, not raw bytes or arbitrary command lines. Implement result application with atomic validation of ownership, checksum, job attempt and output references. Model partial success and dependency DAG; avoid Django media algorithms. Exercise the local port with test-only service doubles. Require production wiring to fail closed and provide manual recovery, quotas, rate limits and backpressure. Define deletion/cancellation races and late-result cleanup.

## Ecosystem scope

Use the approved submit, cancel and attempt-result routes. Bind acceptance to the tenant, active attempt, deadline, selected profile and verified immutable output. Exercise duplicate results, an outbox crash, late completion after deletion and a partial derivative failure. Preserve a verified master when an optional output fails. The independent worker owns FFmpeg or model execution. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A3](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A3.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Duplicate and stale callbacks, worker outage, partial output, timeouts/cancellation and retry tests; no FFmpeg invocation in Django; authenticated completion only; state remains consistent with outbox.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
