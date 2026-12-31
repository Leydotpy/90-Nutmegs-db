# DJ-06 review packet — Identity and authentication acceptance

31 December 2026 · READY_FOR_REVIEW · `rewrite/django-greenfield`

**Decision requested** — Accept the integrated identity gate for subsequent Django domain work. This review leaves issuer activation, factor enrollment, staff activation, legacy import and production cutover closed.

## Scope and revisions

- All eight dependencies have recorded human approval. See [06A account](../dj-06a/REVIEW_PACKET.md), [06B browser](../dj-06b/REVIEW_PACKET.md), [06C social](../dj-06c/REVIEW_PACKET.md), [06D issuer](../dj-06d/REVIEW_PACKET.md), [06E factors](../dj-06e/REVIEW_PACKET.md), [06F client sessions](../dj-06f/REVIEW_PACKET.md), [06G staff](../dj-06g/REVIEW_PACKET.md) and [06H lifecycle](../dj-06h/REVIEW_PACKET.md).
- The reviewer authorized resumption and the pending ecosystem amendment. The rewrite advanced from `78d23be` to [the approved documentation base](https://github.com/Leydotpy/90-Nutmegs-db/commit/85d53a37a3251be450534f78f208e1d29a7eaee5). The [tracker](../../IMPLEMENTATION_TRACKER.md) recorded intake at `5ea4ad1`. [GF-A1](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A1.md) keeps acceptance with Django. EC-ADR-10 through EC-ADR-19 remain proposals. No media grant, standalone identity service, Rust dependency or change to DJ-04/05 interfaces.
- [Mixed credential regression](https://github.com/Leydotpy/90-Nutmegs-db/commit/5eb13491f9e806a17a0b601018ac2c206ce33abe) and [three-client qualification](https://github.com/Leydotpy/90-Nutmegs-db/commit/4d2e590705b124cd8efd9b68e965813fa65eb2b9). [Final runtime candidate](https://github.com/Leydotpy/90-Nutmegs-db/commit/ffac8db2a3cea19c456ab3e5ddaa7cdfd066ccb7) adds the separate transport security patch. The subsequent documentation commit records results. The Cloud workspace failed to start. Checks used fresh GitHub Actions checkouts and services local to each runner. No developer working tree or deployed environment was accessed.

| Owner and changed paths | Reason |
| --- | --- |
| Issuer · [protocol checks](../../src/tests/oidc_toolkit/checks.py) | Sign a second owner into the browser. Cookie alone gives 401, a valid Listener bearer resolves solely to its original subject, and revocation returns 401 while the unrelated session remains signed in. |
| Client and lifecycle · [BFF checks](../../src/tests/bff/checks.py), [integrated checks](../../src/tests/lifecycle/checks.py) | Correct the two-client timing label. Establish three simultaneous 200 responses for one UUID including a provisioned Admin, confirm global logout from Studio and require denial at each BFF, resource and refresh endpoint. |
| Runtime · [project pins](../../src/pyproject.toml), [application lock](../../src/uv.lock), [transport lock](../../src/event_transport/uv.lock), [CI check](../../src/scripts/check.sh) | Upgrade both web and jobs within the Django 5.2 security line. In the isolated Broka interpreter only the transitive Django patch changes. Check whitespace against the same immutable base used for contract comparison. |
| Documentation · [architecture](../IDENTITY_ARCHITECTURE.md), this packet and the tracker | Record which qualification profile supplies each guarantee, preserve approvals and identify outstanding owners. |

## Historical crosswalk

[SF-05 at the approved historical checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/blob/9c7c94e595c127f035e5a5a5043f5e22df627bf6/agents/SF-05_identity_authentication_authorization.md) · [12 extracted rows](../dj-00/sf-requirements.csv) · [identity client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md). The mapped master sections are Part I §§24 and 44 and Part II §§42–43. [ADR 0002](../adr/0002-identity-and-tenancy.md) governs session and authorization limits. [ADR 0006](../adr/0006-browser-account-proofs.md) and [ADR 0007](../adr/0007-upstream-social-identity.md) govern account proof and provider binding.

| SF-05 lines | Requirement and disposition | Acceptance evidence or remaining owner |
| --- | --- | --- |
| 37 | The native identity amendment retires the conditional Clerk path in Part I §24.1. Retain a restricted offline crosswalk. | [Foreign bearer rejection](../../src/tests/lifecycle/checks.py) covers three resources and erasure. [Fixture reconciliation](../dj-06h/LEGACY_RECONCILIATION.md) precedes DJ-23. |
| 38, 78 | One immutable identity with a unique, stable external mapping. | [Bootstrap and races](../../src/tests/test_identity.py), [upgrade and exact issuer lookup](../../src/tests/test_account_foundation.py), verified email change and shared subject in the issuer suite. |
| 39, 79 | Explicit credential by endpoint, including mixed session and bearer submissions. | The surface table below separates account proofs, BFF cookies, OAuth client credentials and resource tokens. The new two-owner test checks priority and revocation. |
| 40, 47, 81 | §§24.3 and 44.3 require auditable staff authority. Avoid job-title permission classes. | [Staff tests](../../src/tests/staff_access/checks.py) verify group permissions, reviewed appointments, object checks, independent approval, revocation and restricted audit access. DJ-11–13 retain team, billing and commercial change audit. |
| 41 | §44.1–2 protects follower identity, private fields and secrets. | UserInfo returns only `sub`. Staff audit output is restricted and redacted. DJ-15 must limit default follow data to `followers_count` and `is_following`. DJ-19 owns aggregate reporting and listener privacy. |
| 42, 46, 80 | §24.2 separates authentication and authorization. Client assertions and identity claims cannot award commercial rights. | A valid token establishes the maximum scope. Current Django policy decides access. Staff tests deny invented roles and cross-client privileges. DJ-11 owns tenant roles and DJ-12 owns entitlements. |

Part II §§42–43 carry forward shared rate limits, secure configuration, audit, deletion and minimization. Under [ADR 0004](../adr/0004-data-lifecycle.md), retain redacted operational logs for 30 days and minimal privileged audit data for 365 days. Each new high-risk feature still needs a threat model, abuse limits, scoped audit and an erasure or retention plan. Upload validation belongs to DJ-09/10. Playback, follows, comments, creator content, billing, analytics and clips require their own deletion treatment. DJ-19 must document purpose, access, precision, aggregation and retention before collecting behavior. No creator access to identifiable listener activity is implied.

## What the integrated gate verifies

Django Auth owns `identity.User` from `identity.0001_initial`. `AUTH_USER_MODEL` points there before the auth graph runs. Tests preserve existing UUIDs, relationships and inactive state across the bootstrap upgrade and enforce swappable references and immutable UUIDv4 in PostgreSQL. Concurrent reservations have one owner. A verified `(iss, sub)` resolves only to the active local account. A changed or reused email cannot change the subject. The social binding uses its own unique `(provider, subject)` pair.

| Surface | Credential and failure cases exercised |
| --- | --- |
| [Normal routes](../../src/config/urls.py) | Liveness and readiness explicitly allow anonymous probes. The normal v1 URL list contains only schema metadata. The [image test](../../src/scripts/smoke-image.sh) checks anonymous schema access over a secure request. No business route gains authority from Django's default session authentication. New resources must explicitly require resource-bound access tokens and live domain checks. |
| [Browser account](../../src/tests/test_public_accounts.py) | Central `/accounts/` and `/_allauth/browser/v1/` use the account session. Check CSRF, session-bound verification, canonical login, generic signup/reset responses, rate limits, expired/replayed challenges and fresh proof for sensitive changes. |
| [Social](../../src/tests/test_social_accounts.py) | Google and Apple callbacks bind state, nonce, signature, issuer, client and subject. Reject replay, cross-browser substitution, email-only takeover and last-credential removal. Explicit linking requires verified owner and recent password proof. Test cancellation, upstream loss and repeat Apple consent without email. |
| [Issuer](../../src/tests/oidc_toolkit/checks.py) | One installed Django OAuth Toolkit 3.4.1 provider in isolated settings. Three static confidential registrations, exact HTTPS callback and logout URLs, code only, mandatory S256 and client-secret Basic at exchange. Reject incorrect client, verifier, redirects, consent expansion, concurrent code redemption and replay. |
| [RP verification](../../src/tests/oidc_rp.py) and [BFF](../../src/tests/bff/application.py) | Require a live transaction, state and pinned issuer. Verify RS256 with the selected JWKS key, `iss`, `aud`, `sub`, `iat`, `exp` and nonce. Match exact client, `azp` if present, and UserInfo subject. Observe original `auth_time` across refresh. Test overlapping keys, retirement and family revocation. JWKS cache bound is 30 seconds. |
| Resource and renewal | Opaque bearer checked against issuer state, client, exact resource, scope, deadline, active user and grant. Reject cross-client, expired, ID, social, headless, refresh and foreign tokens. Missing or invalid bearer returns 401 and insufficient scope returns 403. Rotate on use, preserve narrowing, serialize BFF refresh and close the family on replay. No blind retry after an ambiguous exchange. |
| [MFA](../../src/tests/mfa_sessions/checks.py) and [recovery](../../src/tests/mfa_sessions/recovery_checks.py) | Enforce enrollment proof, rate limits, TOTP replay protection and user-verified passkeys in Chromium. Bind grants to devices. Recheck revocation after password reset or device removal. Verify single display, independent salted verifiers, one winner on concurrent redemption, rotation and migration rollback. |
| [Three clients](../../contracts/bff/v1/README.md) | Chromium exercises one browser and separate HTTPS origins. Each BFF owns its host-only secure cookie, CSRF and private token store. Reject unsafe return paths, forged callbacks and stale assurance. Local logout revokes that family and preserves another client. Confirmed global logout closes central authority. Denial occurs on use, without assuming a back-channel notification. |
| [Privileged access](../../contracts/staff/v1/README.md) | Ordinary users cannot open Admin. The identity-only profile denies the Admin proof resource. The staff profile requires the exact Admin `/api/v1/staff/` audience, action scope, live reviewed appointment, matching group permission, object policy and recent device-bound TOTP or user-verified passkey. Social login, recovery, email, role flags and Listener/Studio credentials cannot stand in for this proof. Verify dual control, read-only audit console, bounded emergency response and deprovisioning. |
| [Guest binding](../../src/tests/bff/guest.py) | The Listener BFF presents its server-issued reference after authentication. A repeat produces one binding and another account cannot claim it. DJ-15 owns transactional queue and library transfer. |
| [Lifecycle](../../src/tests/test_account_lifecycle.py) | Suspension invalidates devices and grants, including a racing refresh. Reactivation cannot revive credentials. Browser-only deletion rejects bearer substitution and requires same-origin CSRF plus recent reauthentication. A 202 immediately ends authority. The DJ-05 outbox transition is atomic. Completion waits for holds and required independent owner receipts, with the 30-day policy in [the lifecycle runbook](../dj-06h/LIFECYCLE.md). |

**Time limits in qualification** — Authorization codes last at most 60 seconds. Access and ID tokens last at most 300 seconds, clipped to the grant deadline. Idle and absolute limits are seven days and 30 days for Listener, 30 minutes and 12 hours for Studio, and 15 minutes and four hours for Admin. A privileged grant also expires by five minutes after explicit MFA. A responder appointment lasts at most 15 minutes. Renewal cannot extend original sign-in authority. The tests enforce the 60-second global logout ceiling and check the first protected use after loss of authority.

**Installed profiles** — CPython 3.14.8, uv 0.12.23, Django 5.2.20, DRF 3.18.3, PostgreSQL 17.12 and Valkey 8.1.12. The ordinary application uses django-allauth 65.23.1. [ADR 0008](../adr/0008-central-issuer-qualification.md) isolates the toolkit issuer after the allauth trial exceeded the Studio deadline. [ADR 0009](../adr/0009-one-way-recovery-codes.md) isolates the recovery wheel `65.23.1+nutmegs.2` in disposable MFA profiles. The build checks the upstream hash and [result hash](../../src/tests/mfa_sessions/provider/wheel.sha256). Playwright 1.65.3 drives Chromium with a virtual authenticator. No second issuer is enabled in the app.

## Checks and observed results

The first [Django](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53002967249), [issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53002967301) and [MFA](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53002967259) runs on `5eb1349` exited 1 at the strict audit of Django 5.2.19. After upgrading to 5.2.20, [the application run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53003767882) passed its first audit and exited 1 on transitive Django 6.1.3 in the separate event transport environment. Both sets reported the same seven advisories, CVE-2026-132092, CVE-2026-132809, CVE-2026-115868, CVE-2026-127929, CVE-2026-124827, CVE-2026-119642 and CVE-2026-125673. The transport moved to 6.1.4 with Broka 0.0.2 unchanged.

With the Cloud shell unavailable, the two lock updates used PyPI wheel and source metadata cross-checked against five public uv locks for 5.2.20 and six for 6.1.4. CI used hash-locked installs and strict PyPI audits with no advisory exceptions. The [transport-only diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/4d2e590705b124cd8efd9b68e965813fa65eb2b9...ffac8db2a3cea19c456ab3e5ddaa7cdfd066ccb7) leaves the issuer and MFA profiles identical to their passing revision.

**201 tests passed with no skips** across these runs. Times are observations in the runner environment. They do not establish production latency.

| Workflow and revision | Command from `src/` | Exit | Tests and observations |
| --- | --- | --- | --- |
| [Django](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53004220371) · `ffac8db` | `./scripts/check.sh` | 0 | 126 tests, 79% statement coverage. Locked installs, pip consistency, Ruff format and lint, mypy, contract compatibility, Django checks, clean PostgreSQL migration, drift and applied-state checks, OpenAPI validation and comparison, both dependency audits and scoped secret scan. |
| Same run | `docker compose --profile jobs --env-file .env.example config --quiet` and [image checks](../../.github/workflows/django-greenfield.yml) | 0 | Web, worker and event image builds, transport isolation and health checks before migration and through database outage and recovery. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53003768120) · `4d2e590` | `./scripts/check-issuer.sh` | 0 | 4 deadline and 13 protocol tests. Two-client denial of access and renewal in 0.367 seconds. Dependency audit passed. |
| [MFA and clients](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53003767803) · `4d2e590` | `./scripts/check-mfa.sh controls` | 0 | 11 factor, session and WebAuthn tests. Dependency audit passed. |
| Same run | `./scripts/check-mfa.sh storage` | 0 | 10 one-way recovery, concurrency and rollback tests. |
| Same run | `./scripts/check-mfa.sh bff` | 0 | 15 TLS client and browser tests. Listener denied access 0.266 seconds after Studio global logout. |
| Same run | `./scripts/check-mfa.sh staff` | 0 | 17 staff tests, 93% coverage of selected modules. Deprovisioning through first protected denial in 0.159 seconds. First audit page used 28 queries for 25 rows. |
| Same run | `./scripts/check-mfa.sh lifecycle` | 0 | 5 tests. Global logout through access and renewal denial at all three clients in 1.030 seconds. Suspension through denial at all three in 0.686 seconds. |

The application suite reconciled six synthetic source identities into one mapped and five quarantined. One of six dependent references was an orphan membership. Replay digest `f73c7e6384a697cedf5e0665cae3ff9cfd1629090d8f162a2af92dccc37acabd` matches the approved rehearsal. No historical data was imported.

CI ran `git -C .. diff --check "$CONTRACT_BASE_REV" HEAD` for the two patch pushes. A separate check of added lines across the full concern found no whitespace errors or merge markers. The secret scan covers the greenfield paths listed in `check.sh`. It does not certify all Git history. Provider responses, mail delivery and legacy inputs are fixtures. The provider libraries, PostgreSQL, TLS clients, browser and session checks run locally on the hosted runners.

## Reproduce and review

Use the final runtime candidate in a clean checkout, with uv 0.12.23, Docker Compose, and a Chrome or Chromium executable installed. Set `CHROMIUM_BINARY` if necessary. Use only a disposable database and synthetic accounts. The following sequence uses the same test scripts as CI. For runtime image checks, follow the [build and smoke commands](../../.github/workflows/django-greenfield.yml) on a disposable Linux Docker host. Set the comparison base to cover the full concern when reviewing it.

```sh
git diff --check 85d53a37a3251be450534f78f208e1d29a7eaee5 HEAD
cd src
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
set -a
. ./.env
set +a
uv python install 3.14.8
CONTRACT_BASE_REV=85d53a37a3251be450534f78f208e1d29a7eaee5 ./scripts/check.sh
./scripts/check-issuer.sh
./scripts/check-mfa.sh controls
./scripts/check-mfa.sh storage
./scripts/check-mfa.sh bff
./scripts/check-mfa.sh staff
./scripts/check-mfa.sh lifecycle
docker compose --profile jobs down
```

1. Inspect `test_browser_session_cannot_supply_or_override_the_resource_subject` in the issuer checks. Look for both 401 responses around the 200 for the original UUID and an intact second browser session.
2. Inspect `test_global_logout_ends_listener_studio_and_privileged_admin_access`. Require all three successful proofs before logout, then three sets of 401, 401 and 400 for BFF, resource and renewal. Compare with local logout, deprovisioning, suspension, and device revocation.
3. Compare the legacy replay digest and counts with [DJ-06H](../dj-06h/REVIEW_PACKET.md). Check denial of foreign credentials, blocked reversal of a populated lifecycle schema and the absence of migration or OpenAPI changes in the [candidate diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/85d53a37a3251be450534f78f208e1d29a7eaee5...ffac8db2a3cea19c456ab3e5ddaa7cdfd066ccb7).

## Failure, rollback and remaining work

There is no new schema, API, cookie, token, event or deployment contract. If a qualification fails, keep the affected profile disabled and retain the failing evidence. Revert the scoped test or documentation change in a new commit if needed. Preserve the security fixes or select a subsequently audited patch on the same supported lines. Do not redeploy either vulnerable lock. Disposable migration round trips retire stale grants, require fresh authorization and preserve account and audit data. The populated lifecycle guard requires a reviewed recovery procedure. Never roll back an erasure by reviving credentials.

| Owner | Evidence still required |
| --- | --- |
| DJ-23 | Rehearse isolated ETL with verified source provenance, dependent keys, balances and entitlements, quarantine resolution, recovery/relink, staff reprovisioning and rollback. No legacy password or token import is assumed. |
| DJ-24 | Real email delivery and Google/Apple registration, Apple relay, callback, cancellation, key change, outage and recovery. Integrate actual Listener, Studio and Admin BFFs with protected stores, coordination across replicas and end-to-end logout. Confirm downstream erasure receipts with real owners. |
| DJ-25 | Measure abuse resistance, capacity, failover, revocation propagation, key rotation, backup/restore and incident response. Recheck dependency advisories, secret handling, access policies and retention in the release environment. |
| DJ-26 | Require separate activation decisions, reconciled migration, qualified real integrations, operational evidence and explicit rollout and rollback approval. |

**Programme position** — Human-approved work comprises DJ-00 through DJ-05 and DJ-06A through DJ-06H. DJ-06 awaits review. The 26 unstarted concerns are DJ-07 through DJ-21, DJ-22A through DJ-22F, DJ-22 itself and DJ-23 through DJ-26. Approval of this gate makes only DJ-07 eligible.

**Human review** — Pending in the [implementation tracker](../../IMPLEMENTATION_TRACKER.md).
