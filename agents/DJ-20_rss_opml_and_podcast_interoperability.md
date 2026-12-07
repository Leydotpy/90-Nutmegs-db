# DJ-20 — RSS, OPML and podcast interoperability

**Prerequisites:** DJ-07, DJ-09, DJ-12, DJ-15 (human APPROVED).  
**Historical requirements:** SF-32; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Build public RSS/Atom generation as applicable, private feed access/revocation with scoped credentials, OPML import/export, external feed subscription and refresh workflow. Use bounded network adapter with SSRF defenses (including DNS/rebinding, redirect revalidation, private/link-local addresses and size/time limits), hardened XML parsing and dedupe by canonical feed/item identity. Respect rights and do not ingest remote media without policy. Emit refresh events, provide import status and migration mapping.

## Ecosystem scope

Build feeds from authorized, published Episode representations. A newly registered recording or unselected draft must remain absent from public RSS and OPML-related discovery. Preserve private-feed revocation, licensed assets and secure external fetching. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Malformed XML, SSRF redirects, private feed leak, idempotent imports, duplicate GUIDs, token revocation and standards fixtures; no remote fetch from request path.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
