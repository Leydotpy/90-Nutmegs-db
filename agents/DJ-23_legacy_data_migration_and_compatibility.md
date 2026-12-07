# DJ-23 — Legacy data migration and compatibility

**Prerequisites:** DJ-22, DJ-13, DJ-19 (human APPROVED).  
**Historical requirements:** SF-00, SF-01, SF-04, SF-06, SF-19, SF-26, SF-45; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Use isolated legacy read-only source and distinct target database, inventory and map tables/IDs/foreign keys/provider references/identity, money and timestamps. Create resumable idempotent ETL with checkpoints, dry run, reports and reject/quarantine strategy. Reconcile counts, sums, relationships, assets, entitlements, permissions and sample playback/library state; validate frontend/API compatibility or intentional versioned break. Define cutover freeze or approved CDC, rollback and old-system read-only retention; no production writes without specific approval. Design migration earlier in DJ-00/01; execute rehearsals here.


Execute the approved DJ-06H identity migration design on isolated fixtures/source only, verify immutable Clerk mapping, collision quarantine, verified recovery/relink and dependent user references. No assumed password portability, email-only merges or real cutover. Staff MFA/provisioning revalidated.

## Ecosystem scope

Where present in the authorized snapshot, reconcile broadcast references, selected recordings, immutable object versions, draft links and rights with their owners. Rehearse retry and rollback with tombstones and the approved identity crosswalk intact. Demonstrate that retry or cutover cannot start two productions, publish twice or recreate erased data. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A6](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A6.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Repeat migration produces same results; representative synthetic/redacted fixture and staging rehearsal; discrepancies zero or approved; rollback restores safe service; no raw secrets/PII in artifacts.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
