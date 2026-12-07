# DJ-14 — Playback progress and listening sessions

**Prerequisites:** DJ-06, DJ-07, DJ-12 (human APPROVED).  
**Historical requirements:** SF-10, SF-29, SF-31, SF-43; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Create canonical progress keyed by listener/episode and active playback sessions with device IDs, sequence/version and positions; bound duration and clamp/reject impossible inputs. Implement guest/auth progress and merge rules; continue listening and completion; playback speed, chapters/sleep timer preferences only when backend ownership necessary. Define multi-device conflict policy and seek vs stale update semantics, playback access on session creation/refresh and device revocation. Distinguish authoritative state from analytics.

## Ecosystem scope

Track listener and device progress in the product domain. Where a programme descriptor supplies a time mapping, bind progress to its revision or epoch and exercise seek, reconnect and discontinuity. Preserve on-demand progress independently. EC-ADR-11 and EC-ADR-18 still need review before claiming cross-service timing guarantees. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Concurrent devices, stale updates, restart/seek, guest merge, entitlement expiry, bounded positions; no duplicate progress sources; query budget and OpenAPI tests.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
