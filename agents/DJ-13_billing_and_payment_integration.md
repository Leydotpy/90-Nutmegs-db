# DJ-13 — Billing and payment integration

**Prerequisites:** DJ-05, DJ-12 (human APPROVED).  
**Historical requirements:** SF-09; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Define provider adapter and verified checkout/webhook/reconciliation flow; select providers only after ADR and review existing SDK capabilities. Verify raw body signature, timestamp, replay ID and merchant/account scope; use provider event ledger and idempotent transition service. Handle renewal, refund, chargeback, cancellation, failed payment, out-of-order events and manual reconciliation. Never store PAN/CVV or treat browser redirects as payment confirmation. Audit and redact events; use integer minor units and currency.

## Ecosystem scope

Retain the authenticated payment ledger and merchant-scoped reconciliation, including the existing sandbox check. A sponsor cue, playback or ad impression has no authority to change payment or entitlement state. Keep commercial reporting with its product owner. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Invalid signature/replayed/out-of-order callbacks; duplicate payment and refund; sandbox reconciliation; failure leaves access policy consistent; payment data not logged.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
