# DJ-12 — Plans, memberships, subscriptions and entitlements

**Prerequisites:** DJ-06, DJ-07, DJ-11 (human APPROVED).  
**Historical requirements:** SF-07, SF-08, SF-19, SF-39; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Model plan, price, currency/minor units, subscription state, effective dates, product scopes, bundles and explicit entitlement grants/revocations. Separate category taxonomy from payment access. Create single AccessPolicy with structured reasons for media, transcripts, clips, live and downloads. Wire protected signing in DJ-09 and enforce server-side access everywhere; guest/free/public/premium/scheduled and grace-period cases. Provider billing state remains an input, not duplicated authority. No direct card storage.


Use live local user and resource policy; distinguish OAuth scopes from paid entitlement; never grant membership from identity token alone.

## Ecosystem scope

Keep protected programme playback, participation and any companion sponsor offer subject to the product's action-specific policy. Evaluate audience, tenant, resource and eligibility before an adapter issues a grant. Cover revoked access and denied participation or sponsor eligibility independently of media availability. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Matrix of free/premium/expired/trial/grace/revoked/creator/staff cases; money and concurrency invariants; every protected route denies by default; no category-derived payment gate.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
