# DJ-15 — Queues, library and listening intent

**Prerequisites:** DJ-14 (human APPROVED).  
**Historical requirements:** SF-11, SF-12, SF-30; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Implement ordered transactional queue with versioning, add/reorder/remove/clear/shuffle semantics, idempotency and anonymous-to-auth merge policy. Separate playlist/folder/follows/bookmarks/download intent from ephemeral queue and subscription state. Provide user-facing selectors, pagination and rules for smart playlists; no cross-user mutations. Ensure atomic moves and concurrent edits use explicit conflict responses; document frontend optimistic updates.


Implement the guest-to-account queue/library merge against DJ-06F verified user/guest binding, atomic idempotency and replay protection; do not create separate auth identities.

## Ecosystem scope

Keep queue order, guest merge and saved listening intent in their existing owners. A live projection or playback update cannot reorder an account's queue. Exercise the existing merge and replay controls while a media provider is unavailable. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Concurrent reorder and merge with duplicates; guest to auth preservation; folder/playlist ownership and privacy; no drift between queue, progress and library.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
