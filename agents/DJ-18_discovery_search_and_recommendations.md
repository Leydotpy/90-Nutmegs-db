# DJ-18 — Discovery, search and recommendations

**Prerequisites:** DJ-04, DJ-05, DJ-08, DJ-12, DJ-15, DJ-16 (human APPROVED).  
**Historical requirements:** SF-18, SF-35, SF-36, SF-37; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Build editorial shelves, metadata search, football-aware discovery, candidate eligibility, pagination and explainable ranking baseline in SQL. Own recommendation requests, eligible candidates and result filtering; delegate expensive embeddings/ranking/semantic retrieval to independent service. Build versioned search document references and index update/delete events; never expose protected snippets, hidden episodes or personal data via search. Provide bounded deterministic fallback when service unavailable; implement interface for grounded search in DJ-22C.

## Ecosystem scope

Keep recommendation eligibility and editorial visibility in Main Django. A stale live projection or external ranking cannot expose preview, backstage or restricted content. Exercise the bounded product fallback and current entitlement checks on provider failure. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Protected search leakage tests, stale index/deletion, service timeout fallback, query budgets and stable pagination; no ML training/inference in Django.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
