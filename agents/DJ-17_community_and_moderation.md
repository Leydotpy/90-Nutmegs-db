# DJ-17 — Community and moderation

**Prerequisites:** DJ-05, DJ-06, DJ-07, DJ-08, DJ-12 (human APPROVED).  
**Historical requirements:** SF-16, SF-41; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Design comments/replies/reactions/polls and match/episode discussions with canonical moderation states, reporting and audited moderator actions. Enforce parent thread integrity, visibility, rate limits, duplicate reactions/votes, edit/delete policy and abuse controls. Use explicit service commands and events, avoid signals as critical state transitions. Define privacy retention, block/mute and appeal handling where required.

## Ecosystem scope

Community owns chat, polls, comments and reactions. Only an authorized, moderated selection may become a production cue. Exercise denied participation and withdrawal of a selected item. Keep raw interaction traffic and personal data out of the production feed. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Cross-thread and cross-tenant denial, reaction/vote race tests, moderation audit, rate-limited abuse and private content access checks.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
