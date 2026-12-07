# DJ-08 — Football taxonomy and sports metadata

**Prerequisites:** DJ-07 (human APPROVED).  
**Historical requirements:** SF-06, SF-35; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Define canonical countries/regions, competitions, seasons, clubs/teams, players, fixtures/matches and content links; distinguish sports season from podcast season. Stable external provider IDs, provenance and aliases; idempotent imports and conflict resolution; manage editorial relationships and corrections. Model timezone-aware kickoff and status changes without building a sports-data provider from scratch. Expose football browsing and filtering; defer graph enrichment to DJ-22C.

## Ecosystem scope

Retain the provider, stable source event ID, source time and correction history for football facts that a broadcast may later display. Exercise duplicate or corrected observations against the same fixture. Product metadata can be verified independently of programme clocks and media services. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A2](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A2.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Duplicate provider ID and rename/transfer edge cases; match/team integrity; stable public IDs and filters; provider failure isolated.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
