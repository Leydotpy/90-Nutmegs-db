# DJ-22C — Football intelligence and semantic search

**Prerequisites:** DJ-08, DJ-16, DJ-18 (human APPROVED).  
**Historical requirements:** SF-35, SF-36; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Model entity mentions, timecodes, evidence, confidence, provenance and editorial corrections. Define entitlement-aware semantic query contract and grounded answer citations, source filtering before exposure; store approved results only where needed. Treat model output as untrusted; protect against prompt injection/data leakage and allow abstention. No embedding generation or LLM inference in web runtime.

## Ecosystem scope

Keep football facts, corrections and citations traceable to their authoritative provider and content revision. Apply current access checks to results even when an index is stale. Ranking and model execution stay in independent services. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Wrong/stale entity correction, premium segment leakage, injection fixture, no-evidence response, source deletion and external-service fallback.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
