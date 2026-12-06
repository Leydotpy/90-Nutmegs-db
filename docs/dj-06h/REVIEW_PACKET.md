# DJ-06H review packet

**Account lifecycle, legacy Clerk migration and security audit** · 6 December 2026

The reviewer approved DJ-05 and DJ-06G on 6 December. DJ-06A, DJ-06C and DJ-06E already had human approval. DJ-06H was the sole eligible concern at clean base `3f1700123d19994a6bd8a346deed445ce7d41e89` on `rewrite/django-greenfield`. The historical scope is SF-05, Part I §§24 and 44 and Part II §§42–43. ADRs 0002, 0004, 0008 and 0009 govern identity, retention, issuer qualification and recovery. [Concern](../../agents/DJ-06H_account_lifecycle_legacy_clerk_migration_and_audit.md) · [Source map](../SOURCE_SECTION_MAP.md) · [Tracker](../../IMPLEMENTATION_TRACKER.md)

## Scope and acceptance

| Criterion | Evidence |
|---|---|
| Immediate revocation across accounts and applications | A previously authorized Listener, Studio and Admin lose protected access after suspension. Existing central cookies, an unexchanged code, access tokens and refresh tokens fail after reactivation. A concurrent refresh cannot restore a family. A staff appointment requires fresh provisioning. [Issuer and BFF tests](../../src/tests/lifecycle/checks.py) |
| Verified owner erasure | The central account endpoint requires same-origin CSRF, an authenticated verified owner and fresh explicit reauthentication. Tests cover stale proof, submitted ownership, rate limit and a foreign credential. Pending deletion removes password and factor authority and signs out the owner. [Browser endpoint](../../src/domains/identity/erasure_view.py) |
| Scoped retention and completion | An authenticated privacy role holds a contact while the worker erases the profile. Roles for three owners independently acknowledge the case. An unrelated role, conflicting retry and premature completion fail. The worker closes the case once after release. [Erasure service](../../src/domains/identity/lifecycle.py) · [Commands and role grants](LIFECYCLE.md) |
| Durable pseudonymous evidence | Every transition has one audit record and one versioned protobuf event. The outbox rolls back atomically on failure. Concurrent suspension produces one transition. Redaction tests inspect the serialized event and logs. The deletion case ID travels as the pending event ID. [Application and reconciliation tests](../../src/tests/test_account_lifecycle.py) |
| Existing data and rollback | An upgrade exercise indexes authenticated, recovery and staged-login sessions without changing their bytes. The worker preserves unrelated sessions. Audit changes and early deletion are rejected. Reversing a populated lifecycle schema is refused. [Migration and rollback guards](../../src/domains/identity/migrations/0006_account_lifecycle.py) |
| Clerk separation and reconciliation | A signed foreign issuer credential fails at all three resources and at the deletion endpoint. The fixture distinguishes source PK and issuer/subject, quarantines ambiguous claims, requires independent recovery, detects orphans and validates dependent references. PostgreSQL rejects reassignment. A repeated rehearsal produces the same crosswalk and rolls back all staged rows. [Fixture planner](../../src/tests/lifecycle/legacy.py) · [Inventory, assumptions and recovery](LEGACY_RECONCILIATION.md) |

## Reviewer verification

Use Python 3.14.8, uv 0.12.23, Chromium, PostgreSQL 17.12 and Valkey 8.1.12. In a fresh checkout run the following commands from `src/`. Use the disposable development database role from the example configuration. The scoped role tests use transactional test roles in PostgreSQL.

```sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
set -a
. ./.env
set +a
uv python install 3.14.8
./scripts/check.sh
./scripts/check-mfa.sh lifecycle
./scripts/check-mfa.sh staff
./scripts/check-mfa.sh bff
./scripts/check-mfa.sh all
./scripts/check-issuer.sh
```

The normal suite prints the synthetic crosswalk checksum and reconciliation totals. The dedicated lifecycle suite prints the elapsed time between starting suspension and the last of three protected denials. Inspect the first pending event, the contact-hold case and the repeat-approval behavior in the tests, then compare the recovery and rollback procedures. [Runbook](LIFECYCLE.md) · [Migration rehearsal](LEGACY_RECONCILIATION.md)

Django 5.2.19 and django-allauth 65.23.1 run in the application. Qualification rebuilds the approved 65.23.1+nutmegs.2 provider and exercises Django OAuth Toolkit 3.4.1 with actual PostgreSQL, OAuth exchanges and the three HTTPS reference BFFs. Clerk and downstream evidence use synthetic fixtures. The normal account route ships with the backend, while the issuer remains in its opt-in profile. Real provider and frontend integration belong to DJ-24. DJ-23 and DJ-26 own authorized migration rehearsal and cutover. [Session index](../../src/domains/identity/session_backend.py) · [Issuer adapter](../../src/tests/oidc_toolkit/lifecycle.py)

## Security and operational review

The central risks are stale sessions surviving reactivation, granting access by matching email, losing invalidations on database failure, erasing held data, accepting another owner's receipt and declaring completion early. The service addresses each at an authenticated boundary or database transaction. Routine logs, events and audit rows carry no credentials or mailbox. The restricted migration controls preserve the possibility of reviewed recovery without granting Clerk runtime access. Deployments must configure data owners, grant least-privilege database roles, schedule erasure sweeps, and monitor holds and unacknowledged obligations. Acknowledgement by an external system is a release integration gate. [Operational procedures](LIFECYCLE.md) · [Approved retention policy](../adr/0004-data-lifecycle.md)

Human approval of DJ-06H makes the DJ-06 identity acceptance gate eligible. [Dependency graph](../../IMPLEMENTATION_TRACKER.md)
