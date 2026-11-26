# DJ-02 — Greenfield Django project initialisation

**Prerequisites:** DJ-01 (human APPROVED).  
**Historical requirements:** SF-01, SF-02, SF-03, SF-04; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Create a fresh project in src/ (provisional layout; ADR may revise), with explicit URLs, config and minimal installed apps. Set up pyproject, reproducible uv lock, local environment template, PostgreSQL development/test setup, pytest or Django test runner, Ruff/type checking, CI checks, OpenAPI baseline, health/readiness endpoints and a container build. Do not import old app/ or use its migrations. Start with a clean database and an explicit application settings module; create no domain tables beyond approved bootstrap/identity requirements; custom user model must exist before initial auth migration (coordinate DJ-06 design in DJ-01).


Own the minimal real custom user model and initial migration in the identity app (Django AbstractUser/AbstractBaseUser per ADR), configure AUTH_USER_MODEL before any migrate, ensure all auth/admin FKs swappable and no default auth_user table. DJ-06A extends this model through additive migrations; do not defer creating it to DJ-06A or implement full account flows early.

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Clean checkout can install locked dependencies, start, migrate fresh DB and run tests; no legacy imports; health probes do not disclose secrets; CI demonstrates PostgreSQL checks.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
