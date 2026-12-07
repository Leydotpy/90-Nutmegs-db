# DJ-16 — Transcripts, chapters and accessibility

**Prerequisites:** DJ-10, DJ-12 (human APPROVED).  
**Historical requirements:** SF-15, SF-44; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Own transcript versions, segments, timestamps, language, speaker metadata, chapter ordering, provenance and editorial approval; handle external transcription/AI job references and result validation. Define translation and accessibility state, captions exports, summary versions and human approval before publication. Enforce timestamp bounds against media duration and canonical asset revision; protect premium transcript retrieval. No inference/model SDK in Django. Provide explicit stale-result invalidation and retention/deletion propagation.

## Ecosystem scope

Accept captions, transcript versions and chapter references against the verified source revision, language and time bounds through DJ-10. Test a late ASR result after source deletion and an optional caption failure while the master remains valid. Specialist workers own inference. Editorial approval and access checks govern release. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A3](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A3.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Timestamp/language validation, conflicting edit vs result, protected segment access, translation provenance, versioning and human approval; no fake success in production.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
