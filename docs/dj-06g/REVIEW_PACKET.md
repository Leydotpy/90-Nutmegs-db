# DJ-06G review packet

**READY_FOR_REVIEW** · Staff authentication and privileged access controls · 6 December 2026

The reviewer approved DJ-06F on 5 December. With DJ-06E already approved, DJ-06G was the only eligible concern. Work began at `cebd346479cb3697cdae30493ca0564f80fa1ffb` on `rewrite/django-greenfield`. The scope follows SF-05 Part I §§24 and 44 and Part II §§42–43. ADRs 0002, 0008 and 0009 govern identity, the issuer and recovery. [Concern](../../agents/DJ-06G_staff_authentication_and_privileged_access.md) · [Historical section map](../SOURCE_SECTION_MAP.md) · [Tracker](../../IMPLEMENTATION_TRACKER.md)

## Delivery and ownership

The identity domain owns the appointment, its exact reviewed role and authenticator, the two-person decision, the emergency deadline and the staff audit. The isolated issuer verifies the access token, account, MFA, device and grant on use. Django supplies the account and permissions, allauth verifies the factor and Django OAuth Toolkit owns credential issuance and rotation. The staff qualification profile exposes a versioned API and a read-only audit console. The normal application retires its writable development admin. The public OpenAPI document continues to describe the normal application. [Architecture](../IDENTITY_ARCHITECTURE.md) · [Wire contract and role matrix](../../contracts/staff/v1/README.md)

| Owner | Implementation |
|---|---|
| Identity | [Models](../../src/domains/identity/models.py), [authorization and transactions](../../src/domains/identity/staff.py), [offline installation and expiry commands](../../src/domains/identity/management/commands), [protected audit console](../../src/domains/identity/admin.py) |
| Issuer and API | [Staff profile and resource](../../src/tests/staff_access), [existing BFF integration points](../../src/tests/bff/issuer.py), [ordinary product routes](../../src/config/urls.py) |
| Storage | [Identity migration](../../src/domains/identity/migrations/0005_staff_access.py), [grant binding and reverse migration](../../src/tests/bff/migrations/0002_staff_access.py) |
| Validation | [Staff and migration cases](../../src/tests/staff_access/checks.py), [Chromium passkey case](../../src/tests/staff_access/browser_checks.py), [qualification runner](../../src/scripts/check-mfa.sh), [hosted workflow](../../.github/workflows/mfa-qualification.yml) |

## Acceptance evidence

| Requirement | Observable behavior |
|---|---|
| Restrict Admin entry | An ordinary verified user and an account with forced staff and superuser flags receive 403 at authorization. Listener and Studio credentials and an ID token receive 401 at the staff resource. An Admin access token missing the required scope receives 403. |
| Verify recent assurance | The signed `auth_time` matches the stored primary sign-in. Explicit allauth TOTP or user-verified WebAuthn reauthentication supplies a separate factor ID and timestamp. The five-minute boundary denies access and refresh. A recovery-code session, different enrolled factor and public Google primary sign-in cannot supply staff assurance. |
| Require least privilege and object authorization | Tests exercise the role matrix, permission removal, unrelated managed group addition, direct grants, an unauthorized target and insufficient OAuth scope. Tenant and actor fields supplied by a caller have no authority. Business command owners must check their own object and any second approval within the transaction. |
| Provision and revoke safely | Requester, approver and subject must be distinct. Concurrent duplicate approvals produce one appointment and one event. Stale target revisions, lost actor grants, immutable field updates and conflicting retry keys fail. Replaying a completed removal preserves a newer tenure. Deprovisioning denies the next protected request and subsequent refresh. |
| Protect the Django console | An auditor needs their originating central device and its live read-scoped Admin grant. A different session, custodian and deprovisioned auditor cannot enter. The site rejects writes with valid CSRF, including user/group creation and audit edits. The normal development URL map omits the writable admin. |
| Contain a staff lockout | After the ordinary managers lose their grants, two previously appointed recovery custodians activate a separate responder. The responder reads evidence and revokes a compromised appointment. The exact 15-minute deadline denies access before cleanup, and repeated cleanup records one expiry. Bootstrap cannot be repeated. |
| Preserve privacy and availability | Audit pages contain allowlisted fields, use a 25-row cursor and are uncached. PostgreSQL rejects early audit deletion and alteration. The per-user write throttle returns 429 and preserves another user's budget. A simulated database outage returns 503. Service recovery restores access to a still-authorized user. |

## Verification results

The clean checkout was `4b5f64b730466be8e992cbe16711bbf39a3f5712`. Each suite used a disposable PostgreSQL database. The normal application ran upstream allauth 65.23.1. The MFA, BFF and staff suites rebuilt the approved provider patch. [Implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/4b5f64b730466be8e992cbe16711bbf39a3f5712) · [Diff from the approved base](https://github.com/Leydotpy/90-Nutmegs-db/compare/cebd346479cb3697cdae30493ca0564f80fa1ffb...4b5f64b730466be8e992cbe16711bbf39a3f5712)

| Check | Result |
|---|---|
| `./scripts/check-mfa.sh staff` | Exit 0. All 17 tests passed. The staff policy, console, issuer adapter and API had 93% statement coverage. The first protected request was denied 0.232 seconds after starting deprovisioning. A 25-row audit page took 28 SQL queries. The five scoped modules passed mypy. |
| `./scripts/check-mfa.sh bff` | Exit 0. All 15 three-client, browser and rollback tests passed. Global logout denied the next protected use in 0.335 seconds. |
| `./scripts/check-mfa.sh all` | Exit 0. All 11 MFA, browser and device tests and all ten recovery and storage tests passed. The dependency audit passed. |
| `./scripts/check-issuer.sh` | Exit 0. All four lifetime and 12 protocol tests passed. Package consistency, Django system checks, migration drift and the issuer dependency audit passed. |
| `./scripts/check.sh` | Exit 0. All 117 application tests passed at 76% normal-profile coverage. Formatting, lint, mypy, clean PostgreSQL migration, OpenAPI comparison, contract checks, both dependency audits and the scoped secret scan passed. |
| Repository and application boundary | Both `python docs/dj-00/verify.py` and `python docs/dj-01/verify.py`, Compose configuration validation and `git diff cebd346 HEAD --check` exited 0. Changed-document link targets resolved. The normal URL map resolved account login and excluded the staff API, console and issuer authorization endpoint. |

All 186 tests passed with zero skips on the clean checkout. GitHub passed the staff, SSO and recovery suites, the issuer regression and the application and runtime workflow for this commit. The hosted application job built the runtime images and checked health before migration, during database loss and after recovery. [Staff, MFA and SSO](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247636) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247632) · [Application and runtime](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247653)

## Reviewer verification

From `src/` in a fresh checkout, use uv 0.12.23, Python 3.14.8, Chromium or Google Chrome and disposable PostgreSQL 17.12 and Valkey 8.1.12 services.

```sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
set -a
. ./.env
set +a
uv python install 3.14.8
./scripts/check-mfa.sh staff
./scripts/check-mfa.sh bff
./scripts/check-mfa.sh all
./scripts/check-issuer.sh
./scripts/check.sh
```

The staff runner rebuilds the approved recovery provider in a disposable environment and checks package consistency, types, Django configuration and migration drift. Its cases print the time from submitting deprovisioning through denial and the SQL query count for the first audit page. Inspect the three-person assignment and 15-minute emergency tests alongside the permission matrix. Rehearse the bootstrap only against a disposable installation. [Verification cases](../../src/tests/staff_access/checks.py) · [Bootstrap and incident runbook](../../contracts/staff/v1/README.md#installation-recovery-and-audit)

The suite exercises Django 5.2.19, django-allauth 65.23.1+nutmegs.2, Django OAuth Toolkit 3.4.1, OAuthlib 4.0.1 and PyJWT 2.15.1. HTTPS, OIDC, PostgreSQL, Valkey and Chromium's WebAuthn ceremony run locally. The authenticator is virtual, the Google response is a locally signed fixture and the outage in the staff resource test is injected. DJ-24 owns physical/provider and frontend integration. Product activation and release remain separate decisions. [Issuer qualification](../dj-06d/REVIEW_PACKET.md) · [Recovery qualification](../dj-06e/REVIEW_PACKET.md)

## Migration, rollback and operations

The forward migration adds empty staff tables. Existing users, legacy flags and identity-only Admin proofs receive no appointment. Qualification grants carry the reviewed appointment and proof time. Removing or replacing a tenure invalidates its bindings. PostgreSQL enforces distinct signatories, single-use decisions, immutable appointment attributes and the audit retention floor. The database stores a permanent non-identifying bootstrap latch independently of evidence retention.

For rollback, close staff ingress and keep the populated identity schema and audit evidence. If an earlier build exposes a development admin, keep that ingress closed too. In a disposable rehearsal, reversing `bff.0002_staff_access` retires privileged grant windows while preserving a Listener grant and audit rows. Reapplying it requires fresh Admin authorization. Reversing `identity.0005_staff_access` refuses when appointments, proposals or audit evidence exist. Emergency access expires on use even before the operator runs the idempotent cleanup command. [Rollback test](../../src/tests/staff_access/checks.py) · [Retention and offline recovery](../../contracts/staff/v1/README.md#installation-recovery-and-audit)

DJ-06H requires human approval of both DJ-05 and DJ-06G. DJ-11 owns Studio membership and object policies. Later domain owners implement approval and execution for their own financial, export, moderation and destructive commands. DJ-25 owns deployment scheduling, abuse monitoring and operational drills. [Dependency graph](../../IMPLEMENTATION_TRACKER.md)
