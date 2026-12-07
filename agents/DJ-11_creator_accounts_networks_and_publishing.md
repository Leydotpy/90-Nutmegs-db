# DJ-11 — Creator accounts, networks and publishing

**Prerequisites:** DJ-06, DJ-07, DJ-08, DJ-09 (human APPROVED).  
**Historical requirements:** SF-39; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Build creator profiles, organisations/networks, teams and invitations, role/permission matrix, show ownership and transfer, editorial workflow, draft scheduling and approvals. Creator Studio API scopes are distinct from platform staff. Enforce tenant isolation and audited ownership transitions; prevent orphaned shows and privilege escalation. Use publishing gate for asset readiness, required metadata and rights; defer monetisation package enforcement until DJ-12 and billing until DJ-13.


Use DJ-06 identity and creator membership/step-up contracts; domain owns team permissions and cannot grant staff privileges or mint login tokens.

## Ecosystem scope

Creator membership and editorial authority govern who may select and publish an Episode draft. A future producer role or a successful recording supplies neither show stewardship nor publication approval. Exercise tenant and rights denial through the existing editorial workflow. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A4](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Invitation expiry/replay, ownership transfer, tenant isolation, permission matrix and publish readiness tests; creator API contract and audit evidence.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
