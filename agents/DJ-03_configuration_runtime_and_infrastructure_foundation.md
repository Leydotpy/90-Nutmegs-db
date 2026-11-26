# DJ-03 — Configuration, runtime and infrastructure foundation

**Prerequisites:** DJ-02 (human APPROVED).  
**Historical requirements:** SF-02, SF-03, SF-21, SF-22, SF-24, SF-25, SF-27; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Separate web, lightweight worker, scheduler and one-off migration commands. Explicit environment settings, fail-closed production secrets, trusted hosts/proxies, CORS/CSRF, TLS, cache/broker limits, database pooling budget and timeout rules. Configure structured logs, correlation IDs, dependency checks, local compose and separate images/process profiles; document required external services. Keep media codecs, ML and model SDKs out of web dependencies. Configure CI lint/type/test/migration/schema checks and dependency scans; never run migrations on web startup.


Pin a supported patched django-allauth release with appropriate extras for account/social/headless/MFA/OIDC; 65.23.0 (2026-11-25) is a verified reference security release, recheck newer patches/advisories and compatibility at implementation. Configure environment-specific auth host/issuer, secrets/key storage, shared rate-limit cache, email adapter, cookie/CSRF/CORS/proxy/TLS and secret redaction; no real credentials in repo. DJ-06D qualifies actual issuer.

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Production checks reject unsafe defaults; readiness distinguishes critical dependencies; clean runtime has no FFmpeg/ML dependency; secrets absent from repository/logs; shutdown and concurrency behavior tested.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
