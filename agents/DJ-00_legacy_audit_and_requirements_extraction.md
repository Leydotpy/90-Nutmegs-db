# DJ-00 — Legacy audit and requirements extraction

**Prerequisites:** None (human APPROVED).  
**Historical requirements:** SF-00, SF-01, SF-04, SF-06; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** READY (tracker governs current state).

## Objective and implementation scope
Pin the approved checkpoint commit and compare it with main/work and any user-supplied local checkpoint; do not merge automatically. Inventory legacy apps, models, migrations, routes, auth, tasks, provider calls and frontend consumers. Inspect original master, source map and SF-00–06 review packets; record every requirement as new-build, compatibility, external or retired with rationale. Capture golden HTTP/data fixtures with synthetic or redacted values; identify known defects that must not be reproduced. Record checksum mismatch reported by SF-00; independently compute hashes, do not silently repair provenance. Produce a legacy-to-target route/data/feature matrix, a dependency risk register, and a clean branch layout proposal. No application code or destructive changes.


Audit historical Clerk mappings, verified identity behavior, user/permission relations, anonymous sessions and migration/export feasibility. Record explicit supersession of Clerk runtime, not security/product requirements. Verify no new greenfield work before replacing pack.

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
All 46 SF concerns mapped; immutable references recorded; divergent commits and local changes accounted for; existing tests and failure limits recorded; human approves target scope.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
