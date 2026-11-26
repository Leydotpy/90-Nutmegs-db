# Quality and acceptance gates

Every concern: relevant unit + domain + API/contract tests; security and data invariants; migration drift check (when applicable); format/lint/type checks; `git diff --check`; document actual commands, exit codes and limitations. DJ-02 establishes exact CI commands/toolchain. No blanket pass if test skipped or provider absent. No real production data in fixtures.

- Foundation: locked install, clean database migration, PostgreSQL CI, explicit settings, health/readiness, dependency scan, OpenAPI schema and architecture import checks.
- Domain: transaction/constraint tests, concurrent writes on PostgreSQL, object-level/tenant permission matrix, query count and pagination, idempotency, lifecycle invalid transitions, compatibility contract. Use test isolation; do not rely on SQLite for locking behavior.
- Integration: contract schema evolution, invalid callback signatures, duplicate/stale events, retries/timeouts, failure and recovery, redaction, rate/quota controls, no private data exposure; fake test results distinctly labelled.
- Migration: repeatable ETL, counts/sums/relationships/checksum reconciliation, dry run and rollback rehearsal; no destructive production operations without approval.
- Production: provider-backed tests, load/soak/failure injection, vulnerability and secrets scans, backup/restore drill, release/rollback, observability and alerts. Set numeric budgets/SLOs via DJ-01/25 ADR with measured evidence; do not fabricate results. Review privacy/retention and security risks.

Release cannot pass with mandatory external capabilities mocked, unresolved critical security/data risks, missing rollback/restore evidence, unapproved compatibility breaks or unapproved cutover. Document any optional feature deferral with reviewer, impact, replacement behavior and reactivation criteria.

## Native identity mandatory gates
- DJ-02: AUTH_USER_MODEL configured before any auth migration; clean PostgreSQL migration and swappable references. DJ-03: pinned patched auth dependencies, fail-closed keys/issuer/cookies/hosts, rate limits and email configuration.
- DJ-06D/06: real installed local OIDC issuer tested for discovery, exact callbacks, mandatory S256, token/client/resource binding, code/refresh replay, bounded expiry, logout/revocation, key rotation, live account/permission checks; ID/social/headless tokens not API credentials. No competing issuer. Three-client SSO and staff MFA/step-up enforced; negative tests against cross-client privilege escalation, account linking takeover and enumeration. Record explicit revocation bounds and verified claims; do not assert unsupported OIDC features.
- DJ-24: actual Google/Apple or approved enabled providers and email delivery sandbox end-to-end, provider outage and recovery; real BFF integration evidence required before release, not just harness. DJ-25: dependency advisories, auth rate/abuse and load tests, signing-key and revocation drills, secure backup/access, privacy/redaction and incident runbook. DJ-26 blocks release if mandatory identity gates or approved migration reconciliation fail.
