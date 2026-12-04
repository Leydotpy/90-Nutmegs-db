# DJ-06E · MFA, passkeys and session lifecycle

**BLOCKED · 4 December 2026.** The released recovery provider retains a reversible seed after first display. The PostgreSQL acceptance test fails on the current release. The remaining 11 controls pass in an isolated profile using the real account stack, issuer and browser. ADR 0009 requests authority to qualify a one-way storage implementation within DJ-06E. [Proposed decision](../adr/0009-one-way-recovery-codes.md) · [Concern](../../agents/DJ-06E_mfa_passkeys_and_session_lifecycle.md)

DJ-06B and DJ-06D had human approval at the start. The clean rewrite base was `db1b67eceadd76ef5b417bc00ec809cacac66e45`. Historical requirement SF-05, the identity architecture, the client contract and the session maxima in ADR 0002 govern this work. The approved historical ref remains at `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. [Historical mapping](../TRACEABILITY.md) · [Identity policy](../adr/0002-identity-and-tenancy.md) · [Client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md)

## Acceptance results

| Requirement | Result in the qualification profile |
|---|---|
| TOTP, recovery and rate limits | A fresh TOTP and a recovery code each succeeded once. Reuse was refused. Repeated invalid challenges triggered the allauth rate limit. After recent proof, ten recovery codes were displayed once. |
| Recovery-code storage | **Failed.** PostgreSQL still held the provider's seed after issuance and first display. The mandatory test checks the field's presence without reading its value. A replacement using Django's maintained hashers must also demonstrate a separate recognized verifier for each issued code. |
| Passkeys | Chromium registered a resident, user-verified CTAP2 credential. It declined an unrelated RP ID. The server rejected a signed assertion from another origin under the same RP and rejected a superseded challenge. A valid assertion completed passwordless sign-in, OIDC authorization and API access. |
| Recent proof and factor removal | Sensitive account changes require explicit proof within five minutes. Enrollment, recovery-code display, email changes and removal were exercised. A passwordless user reauthenticated with a passkey and retained the final usable key after attempted removal. |
| Session fixation, expiry, cookies and CSRF | Login rotated the session ID. The old cookie could not access the account. The browser session was denied at seven idle days and at 30 absolute days despite intervening activity. Session and CSRF cookies were secure, HTTP-only, host-only, SameSite=Lax and scoped to the root. Unproved and CSRF-less logout-all requests were refused. |
| Device scope and compromise | The inventory exposed device IDs without session keys. Ending another user's device was refused. Ending one owned device denied its browser, API access and renewal, while a sibling device retained access. Password reset and account suspension denied old access, renewal and browser use on their next checks. |
| Logout and concurrent renewal | Confirmed RP-initiated global logout ended the owner's other central sessions. Logout-all racing a renewal denied use of the old credentials and any successful racing successor. Listener and Studio were checked against the approved 60-second bound. |
| Migration failure and rollback | Removing and reapplying the test-only device-binding migration preserved the user, denied the old unbound grant and allowed fresh authorization. |

## Implementation and scope

The isolated profile builds on the approved Django OAuth Toolkit 3.4.1 issuer. Allauth 65.23.1, Django 5.2.19 and FIDO2 2.2.1 perform authentication and verification. Playwright 1.65.3 drives the browser. The normal account runtime receives the allauth patch and a shared server-side sign-in timestamp helper. Its product migration graph and URLs continue to expose the approved account services. MFA routes and the device-grant migration exist only in the test profile. Public OpenAPI and other repositories have no changes. [Settings](../../src/tests/mfa_sessions/settings.py) · [Routes](../../src/tests/mfa_sessions/urls.py) · [Account state](../../src/domains/identity/account_state.py) · [Pinned dependencies](../../src/pyproject.toml)

Authorization binds a grant to the authenticated user and allauth device on the server. Token exchange, refresh and protected access also require a live originating Django session. Grant creation, rotation and session termination coordinate on the owning user. A missing binding, deleted device, password change or disabled user denies use. The profile generates its encryption and signing keys per process and uses synthetic accounts. The native recovery storage remains a blocker even with encryption enabled. [Device binding](../../src/tests/mfa_sessions/grants.py) · [Session policy](../../src/tests/mfa_sessions/sessions.py) · [Acceptance tests](../../src/tests/mfa_sessions/checks.py)

The official 65.23.0 and 65.23.1 source archives have SHA-256 digests `5e8ca636ef95bd8dc50d715f1f803b79f8121381eb96d243926e0a407c39283c` and `58388ee5b48b35f55c1cee975ca29056f0566fad91713ed07a2ed9a1016694cd`. Their MFA source files are identical. The new pin includes upstream security fixes. The regression checks use supported account and browser operations. [65.23.0 release](https://pypi.org/project/django-allauth/65.23.0/) · [65.23.1 release](https://pypi.org/project/django-allauth/65.23.1/) · [Release notes](https://docs.allauth.org/en/latest/release-notes/recent.html)

## Recorded runs

The following results are for commit `23b9a7159e6184068e16018f12d1bbf2f2b087ae` on `rewrite/django-greenfield`. Local checks used a detached checkout, dedicated PostgreSQL 17.12 databases, Valkey 8.1.12 and Chromium 154.0.8037.57. GitHub used fresh service containers. [Implementation commit](https://github.com/Leydotpy/90-Nutmegs-db/commit/23b9a7159e6184068e16018f12d1bbf2f2b087ae)

| Command or gate | Clean checkout and GitHub result |
|---|---|
| `src/scripts/check-mfa.sh controls` | Exit 0 on both. All 11 tests passed. In the logout-all and concurrent renewal test, every browser, resource and renewal assertion completed in 0.576 seconds locally and 0.592 seconds on GitHub. The limit is 60 seconds. Migration drift, dependency consistency and the hash-locked qualification dependency audit passed. |
| `src/scripts/check-mfa.sh storage` | Exit 1 on both, with one failure. After first display the native authenticator row still contained the seed field. This was the sole failing step in the MFA workflow. |
| `src/scripts/check-issuer.sh` | Exit 0 on both. Four original grant lifetime tests and 12 issuer protocol tests passed, along with the issuer dependency audit. |
| `src/scripts/check.sh` | Exit 0 on both. All 117 application tests passed at 82% coverage. Formatting, lint, mypy, clean migration and drift checks, v1 contract compatibility, OpenAPI comparison, both dependency audits and the secret scan passed. |
| `python3 docs/dj-00/verify.py`, `python3 docs/dj-01/verify.py`, `git diff HEAD^ HEAD --check` | Each exited 0 in the clean checkout. |
| `docker compose --env-file src/.env.example -f src/compose.yaml --profile jobs config --quiet` | Exit 0. GitHub also built the web, worker and event images and checked health before migration, during database loss and after recovery. |
| Runtime boundary | The normal account login resolved. The normal URL resolver, installed apps and migration loader excluded the qualification factors, device bindings and issuer. |

[MFA controls and storage failure](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47371696187) · [Issuer regression](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47371695855) · [Application and runtime](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47371695702)

## Reviewer verification

Start in `src/` of a fresh checkout. Use uv 0.12.23, Chromium or Google Chrome, and disposable PostgreSQL and Valkey services. With Docker Compose available, the following commands run the suite. The test database role needs permission to create temporary databases. [Local setup](../../src/README.md#develop-and-verify)

```sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
uv python install 3.14.8
uv sync --locked --group jobs --group issuer --group webauthn-test
uv run --locked --group jobs --group issuer --group webauthn-test --env-file .env ./scripts/check-mfa.sh controls
uv run --locked --group jobs --group issuer --group webauthn-test --env-file .env ./scripts/check-mfa.sh storage
```

The controls command should exit 0. The storage command should exit 1 with the single assertion that the provider retains a regenerating seed. The workflow runs both commands in separate steps so that the reason for the failed gate is visible. If Chrome is outside the standard path, set `CHROMIUM_BINARY` to its executable. If no system browser is installed, run `uv run --locked --group jobs --group issuer --group webauthn-test playwright install chromium` first. Run `./scripts/check.sh` and `./scripts/check-issuer.sh` with the same disposable services for the normal application and issuer regressions. [Qualification script](../../src/scripts/check-mfa.sh) · [GitHub workflow](../../.github/workflows/mfa-qualification.yml)

## Browser and operational limits

The Chromium test uses a virtual user-verified authenticator. A local HTTPS document supplies the browser origin, and Django's CSRF-enforcing test client delivers the resulting ceremony to the installed RP. No physical authenticator or deployed BFF participated. DJ-24 should exercise the registered central hostname over real TLS with a platform passkey and a roaming security key across at least two browser engines. Verify enrollment, canceled verification, passwordless return to the intended client, invalid origin/RP, a lost device, and removal of the last usable factor. Check independent BFF sessions after local and global logout. DJ-25 owns outage and operational revocation drills. [Browser case](../../src/tests/mfa_sessions/browser_checks.py) · [Quality gates](../QUALITY_GATES.md)

Rollback of this qualification consists of discarding its synthetic keys, PostgreSQL database and cache. A future change to the persisted recovery format must invalidate old sets, preserve suspension and require verified reissuance. DJ-06F waits for approval of DJ-06E. [Migration rehearsal](../../src/tests/mfa_sessions/migrations/0001_initial.py) · [Decision and rollback requirements](../adr/0009-one-way-recovery-codes.md)
