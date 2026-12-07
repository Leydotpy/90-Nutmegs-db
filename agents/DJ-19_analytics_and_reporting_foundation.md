# DJ-19 — Analytics and reporting foundation

**Prerequisites:** DJ-05, DJ-07, DJ-12, DJ-14 (human APPROVED).  
**Historical requirements:** SF-17, SF-27, SF-38, SF-42; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Define versioned analytics event taxonomy and consent/retention, append-only ingestion with dedupe and event-time rules; distinguish canonical playback state from metrics. Add creator-scoped aggregates and dashboard read models with bounded queries; heavy aggregation external if warranted. Enforce deletion/anonymisation, bot/duplicate controls, privacy thresholds and no sensitive data in events. Expose operational metrics separately from product analytics.

## Ecosystem scope

Keep consented playback, sponsor and commercial reporting in the product analytics domain. Verify deduplication, tenant scope and late-event correction. Operational frame timing and encoder metrics belong to the media owners. A cue command alone is insufficient evidence that a viewer saw an advert. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Duplicate and late events, scoped creator metrics, deletion, privacy controls and load tests; no synchronous heavy aggregation on requests.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
