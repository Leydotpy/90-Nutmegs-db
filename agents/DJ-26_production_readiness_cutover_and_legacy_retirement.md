# DJ-26 — Production readiness, cutover and legacy retirement

**Prerequisites:** DJ-23, DJ-24, DJ-25 (human APPROVED).  
**Historical requirements:** SF-20, SF-28, SF-45; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Run full release acceptance including frontend consumer contracts, PostgreSQL and real providers, migration reconciliation, service degradation and observability. Obtain human approval for deployment/cutover and separate approval for irreversible retirement. Execute staged canary, monitor approved SLOs, roll back on thresholds, retain immutable historical references and data as authorised. Verify no traffic/callers use legacy runtime before removal; preserve required records and retention obligations. Publish final coverage, deployment and operational handover.


Require all identity release gates, explicit migration/recovery communication and staff reprovisioning, tested rollback and verified token/session invalidation before approved cutover. No Clerk runtime fallback or dual issuer; any temporary isolated migration verifier must be retired on approved schedule.

## Ecosystem scope

For G8, reconcile DJ-23 migration evidence, DJ-24 real integration and DJ-25 security, capacity and restore evidence against each required capability, including the applicable G6/G7 profile. Keep unqualified capabilities disabled. Rehearse flag rollback and reconciliation without dual execution. Human cutover and irreversible legacy retirement remain separate decisions. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A6](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A6.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
All required integration tests and restore/cutover rehearsals passed; approvals recorded; no unsafe fallback or unresolved critical risk; release/rollback and support runbooks verified.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
