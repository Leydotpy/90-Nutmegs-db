# DJ-22B — Clips, quote cards and video podcasts

**Prerequisites:** DJ-10, DJ-12, DJ-16 (human APPROVED).  
**Historical requirements:** SF-33, SF-34; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Build clip definitions with source asset/version and validated start/end, quote card metadata linked to transcript provenance, share policy and takedown. Model audio/video variants, track alignment and fallback; request external rendering/transcoding using job contract. Enforce source access at creation and consumption, rights and duration/quota; regenerate only when approved source changes.

## Ecosystem scope

Bind each external clip or quote-card job to licensed source material, immutable inputs, an approved profile and an authorized output. Reject stale results after takedown. A failed optional derivative preserves the verified master. Watch-along participation alone conveys no sporting-footage rights. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A3](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A3.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Out-of-range clips, premium sharing denial, source deletion, stale derivative callback, duplicate jobs and synchronisation metadata tests.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
