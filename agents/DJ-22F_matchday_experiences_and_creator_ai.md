# DJ-22F — Matchday experiences and creator AI

**Prerequisites:** DJ-16, DJ-17, DJ-21, DJ-22C (human APPROVED).  
**Historical requirements:** SF-41, SF-44; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Compose match-centred rooms, discussions, contextual chapters and listen-around-match surfaces using existing domains. Integrate AI-assisted translation, summaries and creator suggestions through ports with provenance, opt-in, review and explicit publish gates. Enforce match/live access and no duplicate community/live owners. Record quality and abuse boundaries.

## Ecosystem scope

Compose the DJ-21 projection, football provenance and moderated selections. Enforce participation rights, preview isolation and licensed assets. Exercise degraded live service, spoiler controls and editorial approval of AI suggestions. Coordinate playback-aligned experiences through EC-ADR-18 when ratified. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A5](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A5.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Match lifecycle, room permission, degraded live service, AI suggestion rejection/approval and protected input/output tests.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
