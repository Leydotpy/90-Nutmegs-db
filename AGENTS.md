# 90nutmegs — Greenfield Django control plane

## Authority and scope
This is a new implementation, not a refactor of the legacy Django application. Preserve legacy Git refs, history, data and requirements; do not copy legacy apps, migrations or wholesale implementations into the target. Legacy tests and fixtures may be adapted where they express valid behavior; known defects must not become requirements. Do not delete the old application or change a live database without explicit approval.

Precedence: current human instructions; this file and approved architecture/ADRs; active DJ concern; original master product/security/data requirements (except superseded implementation and refactor mechanics); existing legacy code as evidence only. Where the new and old specs conflict materially, record and block for review. Never weaken access, privacy, data integrity or production security to resolve a conflict.

For pending DJ concerns, read the reviewed ecosystem amendment alongside the original brief. Use its ownership rules, the approved DJ-04/05 contracts and the local identity ADRs. Treat EC-ADR-10 through EC-ADR-19 as proposals pending ratification. A missing Rust service affects the gate that requires real service evidence. The tracker supplies the prerequisites for independent Django work. [Greenfield ecosystem amendment](docs/ecosystem-amendments/2026-12-06/README.md)

## Start protocol
1. Read this file, `ORCHESTRATOR.md`, `IMPLEMENTATION_TRACKER.md`, `docs/ARCHITECTURE.md`, active `agents/DJ-*.md`, and only the historical sections mapped for that concern in `docs/TRACEABILITY.md` unless DJ-00 requires broader inspection.
2. Verify current branch, worktree, pinned references, user changes and prerequisites. Never run on main or an approved historical checkpoint. The suggested branch is `rewrite/django-greenfield`; require human direction if it already contains work or if divergence cannot be resolved safely.
3. Start one eligible named concern; record IN_PROGRESS. Do not self-approve or implement adjacent tasks early. Log cross-cutting findings with owning task.
4. Implement narrow scope with tests, migrations and contracts where applicable. Keep new business logic independent of Rust implementations; use explicit typed ports and test-only fakes. No real production capability claims without real integration evidence.
5. Run relevant gates, record exact commands/results/limitations, update tracker and submit review packet. Set READY_FOR_REVIEW and stop. Human approval alone sets APPROVED; a commit is not approval. A blocked task must document the dependency and safe next action.

## Invariants
- Django owns business state, permissions, API, jobs and result application; processors own execution; media control plane owns live operational state. No direct access to Django DB from external workers.
- One canonical mutable owner per concept; explicit transactional services and query selectors; no critical hidden signals, duplicated queues, parallel entitlement rules or circular imports.
- PostgreSQL is the authoritative store; cache is disposable. Use DB constraints, explicit transaction/concurrency semantics and safe migrations; test with PostgreSQL, not SQLite alone.
- Strict object-level and tenant access, least privilege, authenticated provider callbacks, replay resistance, redaction, deletion and retention. No client-controlled ownership or direct payment card handling.
- Large uploads/downloads go to storage/CDN. Python Cloudflare operations through pycflare adapters. No FFmpeg, heavy ML, Janus sessions, SDP/ICE or inference in web/ordinary app worker runtime.
- Async effects use durable outbox/inbox and idempotency. Long-running work is not synchronous RPC. No external network calls in database transactions.
- All external capabilities must have versioned contracts, bounded timeouts, failure semantics and verified dependencies. No invented Broka/JRTC/pycflare methods. Development fakes must never be production-wirable.
- Preserve API/data migration traceability; no destructive change to production or legacy without explicit human approval.

## Repository control
`IMPLEMENTATION_TRACKER.md` is the sole mutable execution ledger for the greenfield programme. Historical SF ledger remains read-only evidence at its Git ref. Never auto-approve historical SF work as a new DJ implementation. Keep architecture decisions in ADRs and evidence under docs; link them in the tracker, not additional trackers. Commit only the active scope on the rewrite branch if authorised; never force-push, merge or deploy without approval.

## Identity amendment — controlling decision (v1.1)
Native Django Auth and django-allauth replace Clerk as the runtime identity stack. Read `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md` for identity-related work. Historical Clerk-specific implementation clauses are superseded, not the underlying security/behavior/data requirements. DJ-02 owns the initial custom user bootstrap and must configure AUTH_USER_MODEL before any auth migration; DJ-06A extends/verifies it; DJ-06A–H are individually reviewed and DJ-06 is their acceptance gate. Approved ADR 0008 selects Django OAuth Toolkit for isolated DJ-06D qualification after allauth OIDC failed the Studio deadline. Keep issuer activation gated on human review. Business APIs accept only resource-bound access tokens. Django owns identity and permissions; BFF clients own separate local sessions. Real provider and cutover gates remain DJ-24/26.
