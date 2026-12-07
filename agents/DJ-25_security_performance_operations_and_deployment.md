# DJ-25 — Security, performance, operations and deployment

**Prerequisites:** DJ-22, DJ-03, DJ-05 (human APPROVED).  
**Historical requirements:** SF-20, SF-21, SF-22, SF-23, SF-24, SF-25, SF-26, SF-27, SF-28, SF-45; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Build deployable containers, IaC plan, CI/CD promotion/rollback, secret rotation, private network and least privilege, DB connection and queue capacity, backup/restore and RPO/RTO, incident runbooks and FinOps. Test dependency/security scans, API auth matrix, migration safety, load and failure injection, observability and alerting. Establish SLOs/budgets through measured results; no invented benchmarks. Validate production CDN/private media and resource limits, privacy export/delete and administrative audit.


Qualify identity security/operations: dependency advisories, credential attacks and distributed rate limits, signing-key rotation/emergency revocation, session/logout propagation, staff assurance, auth availability/restore, secure email and incident runbooks. Test allauth deployed settings rather than trusting defaults.

## Ecosystem scope

For each required release profile, measure latency distributions, A/V drift, queue and resource limits, encoder restarts and actual viewer reloads under stated conditions. Exercise stale-generation fencing, renderer or source loss, broker redelivery, storage outage and restore. Record limitations and measured targets with their owners. Keep the original identity, privacy, cost and recovery drills. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A6](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A6.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Documented measured p95/error/queue budget and approved targets; staging restore drill; CI and rollback evidence; security issues resolved or formally accepted; missing real service tests tracked for DJ-26.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
