# DJ-21 — Live broadcasting integration

**Prerequisites:** DJ-04, DJ-05, DJ-07, DJ-09, DJ-10, DJ-11, DJ-12 (human APPROVED).  
**Historical requirements:** SF-40, SF-41; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Define Django-side scheduled live event and product metadata, access/admission policy, broadcast reference and read projection; Media Control owns durable live intent, placement, generations and recording registration. Its orchestrator and media runtime report observed execution. Request authorised live roles, HLS playback credentials and WebRTC promotion/demotion through adapter; do not handle SDP/ICE/Janus sessions in Django. Consume authenticated sequenced events, reconcile disconnected states, link a verified selected recording to one canonical Episode draft through an idempotent editorial workflow.

## Ecosystem scope

Main Django owns editorial `LivePublication`, the stable broadcast reference, entitlement checks, HLS playback descriptors, contributor admission and a sequenced read projection. Media Control owns desired state and recording registration. Test denied preview/backstage access, an unknown command outcome followed by an idempotent retry, event gaps and tombstoned or duplicate completions. A verified, selected recording creates exactly one Episode draft. Publication requires editorial action. DJ-24 exercises the real two-contributor slice. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A5](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A5.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Live role/entitlement denial, reconnect, stale events, duplicate recording and episode creation; contract fake tests; no Janus handle/session management in Django.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
