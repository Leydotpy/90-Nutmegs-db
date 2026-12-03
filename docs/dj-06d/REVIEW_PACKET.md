# DJ-06D issuer qualification

**BLOCKED · Central OpenID Connect provider and OAuth client management · 3 December 2026.** The approved Studio policy caps a grant at 12 hours from its original authorization. On local PostgreSQL, an ordinary renewal at minute five moved the issuer-reported expiry to 12 hours and five minutes. Both the original and replacement refresh tokens had finite lifetimes. Rotation extended the grant beyond its original deadline. [Mandatory assertion](../../src/tests/oidc_candidate/checks.py) · [Approved limits](../adr/0002-identity-and-tenancy.md#one-issuer-three-clients)

The decision requested is permission to qualify Django OAuth Toolkit as the sole replacement issuer candidate. Its standard refresh expiry is also idle-based. A supported way to preserve the original deadline must be demonstrated before client rollout. Django Auth and allauth account/social/MFA retain their existing responsibilities. [Proposed ADR 0008](../adr/0008-central-issuer-qualification.md)

DJ-04 and DJ-06B have human approval. The reviewer approved DJ-06C on 3 December and directed the next concern. Work started from clean commit `7ee71744318b884032b75a6e1d63ed8430f5ce78` on `rewrite/django-greenfield`. The qualification commit is `76655d1090930af1461106be13c566477dfa7992`. The historical requirements are SF-05, Part I §§24 and 44 and Part II §§42–43. [Implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/7ee71744318b884032b75a6e1d63ed8430f5ce78...76655d1090930af1461106be13c566477dfa7992) · [Concern](../../agents/DJ-06D_central_oidc_provider_and_client_management.md) · [Identity architecture](../IDENTITY_ARCHITECTURE.md#qualification-and-fallback)

## What the harness established

| Requirement | Observed result |
|---|---|
| Discovery, JWKS and static clients | Discovery used the configured HTTPS issuer and same-origin endpoints. Listener and Studio exchanged confidential codes using distinct registrations and HTTP Basic client secrets. Admin was registered with interactive grants disabled. The three registrations denied the client-credentials grant. The issuer profile disabled dynamic registration and client metadata fetching. |
| Redirects, consent, PKCE, state and nonce | An unregistered redirect produced the issuer's error page and no redirect. A negotiated plain challenge, a missing verifier, an incorrect verifier and a code presented by another authenticated client failed. The successful code exchange used S256. A CSRF-checked consent form allowed scope reduction or refusal. The RP fixture rejected a mismatched state or nonce. |
| Code lifetime and concurrent delivery | An authorization code failed after 61 simulated seconds. Concurrent delivery of one legitimately issued code gave one successful exchange and one refusal on PostgreSQL. |
| Token validation | ID tokens verified against discovery keys, expected issuer, RP audience, nonce, signature and expiry. The opaque access token's authenticated introspection response identified the issuer, local UUID, client, exact resource, granted scopes, purpose and expiry. The fixture API used allauth's published DRF authentication and scope permission plus explicit checks for the token type, live user, owning client and exact resource. Cross-client introspection, an incorrect resource, insufficient scope and a suspended user were denied. ID, refresh, social provider and headless credentials could not authenticate the fixture API. |
| Refresh and explicit revocation | A normal renewal produced a distinct refresh token and made the previous token inactive. Scope reduction survived renewal. Idle tokens became inactive at expiry. Revoking the current refresh token made its associated access tokens inactive. |
| Local logout | The issuer rejected the other client's post-logout destination. A CSRF-checked logout confirmation redirected to the registered destination with the original state, closed the issuer browser session and revoked the initiating client's tokens. |
| Key rotation and removal | Both public keys appeared during overlap. Issuance switched to the newer signing key, and the fixture verified tokens issued under either key. After removal, a freshly retrieved JWKS verified only the retained key. The test used a 30-second JWKS cache lifetime. |
| Absolute grant lifetime | **Failed.** In a one-hour finite-expiry profile, ordinary refresh and idle expiry worked. With Studio's 12-hour policy and both operations on a controlled clock, rotation at five minutes extended the actual deadline by 300 seconds. The mandatory assertion exits nonzero. |

**Outstanding issuer assurances.** The pinned provider requires PKCE by default for public clients. Its supported configuration does not establish mandatory initiation with S256 for every confidential client. The release also supplies no documented guarantee of revoking the entire family upon reuse of a spent refresh token. Explicit client revocation and a single client's logout passed. Cross-client global revocation within 60 seconds and the three actual BFF sessions still require proof. No product endpoint is authorized to accept this candidate's credentials. [Pinned vendor configuration](https://github.com/pennersr/django-allauth/blob/65.23.0/docs/idp/openid-connect/configuration.rst) · [Client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md#renewal-logout-and-lifecycle)

## Validation results

| Check at the qualification commit | Result |
|---|---|
| `src/scripts/check.sh` on a clean detached checkout and new PostgreSQL database | Exit 0. All 117 application tests passed in 85.256 seconds, with 83% project statement coverage. Locked installs, dependency consistency, Ruff, mypy on 66 files, migration checks, Protobuf compatibility, OpenAPI validation and diff, both dependency audits and the scoped secret scan passed. |
| Isolated `ProtocolChecks` on a fresh PostgreSQL test database | Exit 0. All nine tests passed in 18.330 seconds. |
| Isolated `GrantDeadline` on a fresh PostgreSQL test database | Exit 1. The one mandatory policy test failed on the 300-second extension. |
| Hosted application suite | All 117 tests passed in 82.984 seconds with 83% statement coverage. Compose validation, web, jobs and event image builds, and the migration and service outage/recovery smoke checks passed. [GitHub Actions run 47087859713](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47087859713) |
| Hosted issuer qualification | The nine protocol tests passed in 15.250 seconds. The mandatory test failed on the same 300-second extension. [GitHub Actions run 47087859857](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47087859857) |
| `python3 docs/dj-00/verify.py` and `python3 docs/dj-01/verify.py` | Both exited 0. The historical reconciliation, 25 contexts, 136 owned concepts and 41 ER relationships verified. |
| `docker compose --env-file src/.env.example -f src/compose.yaml --profile jobs config --quiet` and `git diff HEAD^ HEAD --check` | Both exited 0 at the qualification commit. |

## Environment and reproduction

The harness uses Python 3.14.8, Django 5.2.19, django-allauth 65.23.0, OAuthlib 4.0.1, PyJWT 2.15.1 and Django REST framework 3.18.3. The issuer, Django sessions, database transactions, token exchange and signing/verification are real. The browser, RPs and resource endpoint use Django's in-process HTTPS request transport, synthetic accounts, disposable registrations and generated keys. The time-based checks advance the test clock. The normal application URL and migration graphs exclude the test issuer, and the runtime image excludes the test package. [Harness](../../src/tests/oidc_candidate) · [Published library integration](https://github.com/pennersr/django-allauth/blob/65.23.0/docs/idp/openid-connect/integrations.rst)

The published source archive's SHA-256 was `5e8ca636ef95bd8dc50d715f1f803b79f8121381eb96d243926e0a407c39283c`, matching the lockfile. All 36 installed OIDC Python files compared byte-for-byte with that source. On 3 December, PyPI listed 65.23.0 as the current release and its advisory feed and GitHub's advisory query for the exact version returned zero entries. The reviewed release notes place client-owned revocation and S256-method enforcement in 65.22.0, logout redirect validation in 65.19.1 and the client metadata host restriction in 65.23.0. [PyPI release](https://pypi.org/project/django-allauth/65.23.0/) · [Release notes](https://github.com/pennersr/django-allauth/blob/65.23.0/ChangeLog.rst) · [Lockfile](../../src/uv.lock)

On a fresh checkout, run these commands from `src/` with uv 0.12.23 and Docker Compose. The database role needs permission to create Django's disposable test database. [Local setup](../../src/README.md#develop-and-verify)

```sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
uv python install 3.14.8
uv sync --locked --group jobs
uv run --locked --group jobs --env-file .env python manage.py test tests.oidc_candidate.checks.ProtocolChecks --settings=tests.oidc_candidate.settings --noinput
uv run --locked --group jobs --env-file .env python manage.py test tests.oidc_candidate.checks.GrantDeadline --settings=tests.oidc_candidate.settings --noinput
```

The protocol command should pass. The deadline command should exit 1 for this release with the message `Rotation extended the original deadline by 300s`. Run `uv run --locked --group jobs --env-file .env ./scripts/check.sh` to verify the normal application. The issuer-specific GitHub workflow reports a failed release assertion as a failed check. [Issuer workflow](../../.github/workflows/issuer-qualification.yml)

## Data, rollback and next decision

The qualification runner applies vendor migrations to its disposable test database, creates synthetic registrations and destroys the database at the end of each invocation. The source changes add test routes, protocol fixtures, documentation, a CI job and secret-scan coverage. The default URL resolver has no issuer, token or fixture resource route. Local account login still resolves. There is no application schema or issued production grant to roll back. The historical SF reference remains at `9c7c94e595c127f035e5a5a5043f5e22df627bf6`.

DJ-06D requires a human decision on ADR 0008 before replacement qualification. DJ-05 remains available for its independent review, and DJ-06E requires DJ-06D approval. [Implementation tracker](../../IMPLEMENTATION_TRACKER.md)
