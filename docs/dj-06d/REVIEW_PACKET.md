# DJ-06D · Central issuer qualification

**READY_FOR_REVIEW · 3 December 2026.** The reviewer approved ADR 0008 on 3 December 2026 after the original allauth issuer moved Studio’s 12-hour deadline forward on renewal. Django OAuth Toolkit 3.4.1 preserved the original deadline through consecutive rotations in the replacement PostgreSQL profile. The profile exercises the real provider with generated keys, synthetic registrations, Django Auth users and a verified allauth browser login. [Approved decision](../adr/0008-central-issuer-qualification.md) · [Original blocked result](https://github.com/Leydotpy/90-Nutmegs-db/blob/5d47eb17661dc3b98282f0f5b5cbe896e5797b8e/docs/dj-06d/REVIEW_PACKET.md)

DJ-04 and DJ-06B have human approval. This investigation resumed on the clean rewrite branch at `5d47eb17661dc3b98282f0f5b5cbe896e5797b8e`. Its source requirements are SF-05, Part I §§24 and 44 and Part II §§42–43, the approved identity maxima and the DJ-06D concern. [Concern](../../agents/DJ-06D_central_oidc_provider_and_client_management.md) · [Design bounds](../adr/0002-identity-and-tenancy.md#one-issuer-three-clients)

## What was verified

| Requirement | Evidence from the isolated issuer |
|---|---|
| Original deadline | Studio renewed at minute five, then every 25 minutes, including a scope reduction. Each replacement returned the same deadline. Five seconds before it, access and refresh lifetimes were at most five seconds. A newly issued signed ID token in the same browser also expired at the original deadline. Access and renewal failed at the deadline. |
| Finite sessions | Listener grants use a seven-day idle and 30-day absolute cap. Studio uses 30 minutes and 12 hours. A central session idle for seven days could no longer issue a new grant. An active central session reached its 30-day maximum. Missing login or grant-origin evidence denied issuance or use. PostgreSQL rejected a direct extension of the original deadline. |
| Registration and authorization | The isolated discovery document, JWKS and endpoints use one HTTPS origin. Three static confidential registrations have separate callbacks, logout URLs, scopes and resources. Listener and Studio use code flow, S256 and client-secret Basic. Public and staff accounts are denied an Admin grant pending verified staff MFA. Machine and password grants and public client registration are unavailable. |
| Consent and RP validation | The CSRF-protected consent form supports refusal and scope reduction. Each form is bound to the original request. Exact redirect, resource, scope, missing challenge, plain challenge, absent or wrong verifier and client mismatch cases were exercised. The RP verifies response issuer and state, then RS256 signature, nonce, issuer, audience and expiry. |
| Credential purpose and live state | The real toolkit DRF adapter and PostgreSQL authorize opaque access tokens against the exact client and resource. Protected API reads require the granted scope and a live verified local user. The test rejected ID, upstream social, refresh and headless credentials. UserInfo returned only the canonical user UUID. Listener and Studio retained the same subject after verified mailbox change. |
| Concurrency and renewal | An expired code was refused. Two simultaneous exchanges of one code gave one success. Rotation narrowed scopes, denied escalation and rejected use across clients. A retry with a spent refresh credential revoked its family. The same result held with simultaneous legitimate renewals. An independent Studio family remained usable. |
| Local and global sign-out | Revoking an owned refresh credential closed that family even after a rotation. Another client could not revoke it. Confirmed, CSRF-protected central logout immediately denied access and renewal for both clients. A previously issued code and another signed-in browser could not mint replacement grants. A fresh browser login succeeded. Cross-client and unregistered logout destinations were denied. |
| Key rotation | New ID tokens used the replacement RSA key. Old and new signatures verified during overlap. After retirement a fresh JWKS exposed only the new key, and the RP refused the prior key. The fixture cache bound is 30 seconds. Revoking the affected family also denied its outstanding opaque access token. |

The four lifetime checks and the protocol cases are independently runnable. The normal runtime image excludes the qualification package. [Lifetime and protocol tests](../../src/tests/oidc_toolkit/checks.py) · [Test settings](../../src/tests/oidc_toolkit/settings.py) · [Runtime build boundary](../../src/.dockerignore)

## Authority, data and failure handling

The toolkit owns codes, token generation, secret verification, ID signatures and refresh rotation. Its documented validator extension and public models bind the originating verified allauth authentication record to each native grant and token family. The application-owned rows hold user, client, issuer, timestamps, a grant reference and the toolkit’s family UUID. PostgreSQL enforces immutable origin and deadline. Code exchange, renewal and global logout take the same user-row lock. Expiry, wrong client, missing origin, revocation or suspension closes access on the next authoritative check. [Validator](../../src/tests/oidc_toolkit/policy.py) · [Models and migrations](../../src/tests/oidc_toolkit/migrations) · [Versioned provider validator](https://github.com/django-oauth/django-oauth-toolkit/blob/3.4.1/oauth2_provider/oauth2_validators.py)

The locked optional dependency group contains Django OAuth Toolkit 3.4.1 and jwcrypto 1.6.3, alongside the existing Django 5.2.19, allauth 65.23.0 and OAuthlib 4.0.1. All 70 installed toolkit Python files matched the versioned source archive. Its SHA-256 was `c4de73c0765eed55a99ea0fa8433b20664dcc1f43930149cff569abed166c5c2`. The PyPI release feed listed zero advisories on 3 December. The qualification script audits the entire locked runtime plus the issuer group. [Release](https://pypi.org/project/django-oauth-toolkit/3.4.1/) · [Settings](https://github.com/django-oauth/django-oauth-toolkit/blob/3.4.1/docs/settings.rst) · [Models](https://github.com/django-oauth/django-oauth-toolkit/blob/3.4.1/oauth2_provider/models.py) · [Lockfile](../../src/uv.lock)

The qualification schema lives in a disposable PostgreSQL database. Rolling both policy migrations back and reapplying them preserved the existing user and registration, denied the old access and refresh credentials, and permitted a fresh grant. The product migration graph, account entry points and published API schema keep their existing contracts. Signing keys and client secrets are generated inside each run. The preserved SF-00–SF-06 historical reference is `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. [Profile routes](../../src/tests/oidc_toolkit/urls.py) · [Application routes](../../src/config/urls.py)

## Recorded runs

The implementation commit is `e37d73e38a24151c0a6e1cb85ede5739c9c89578` on `rewrite/django-greenfield`. A fresh detached checkout and dedicated PostgreSQL database were used for the local run. [Implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/5d47eb17661dc3b98282f0f5b5cbe896e5797b8e...e37d73e38a24151c0a6e1cb85ede5739c9c89578)

| Command or gate | Result |
|---|---|
| `src/scripts/check-issuer.sh` | Exit 0. Four lifetime checks and 12 protocol checks passed, including the migration round trip. System checks, migration drift, dependency consistency and the hash-locked issuer audit passed. |
| `src/scripts/check.sh` | Exit 0. All 117 application tests passed at 83% coverage. Format, lint, mypy, migrations, descriptor compatibility against `5d47eb1`, generated OpenAPI comparison, both dependency audits and the scoped secret scan passed. |
| `python3 docs/dj-00/verify.py`, `python3 docs/dj-01/verify.py`, `git diff HEAD^ HEAD --check` | All exited 0. The pinned historical audit and architecture checks passed. |
| `docker compose --env-file src/.env.example -f src/compose.yaml --profile jobs config --quiet` | Exit 0. GitHub also built the web, worker and events images and passed database outage and recovery checks. |
| `python manage.py test tests.oidc_candidate.checks.ProtocolChecks --settings=tests.oidc_candidate.settings --noinput` | The nine previously passing allauth reference checks also passed after extracting the shared RP fixture. The original deadline failure is preserved at its historical commit. |
| Runtime boundary | The normal URL resolver exposed account login. Both issuer apps, their migrations, discovery, token and test-resource routes were absent from the normal profile. |

On the same commit GitHub passed both workflows. Time from initiating confirmed global logout through denial of both access and refresh on both clients was 0.460 seconds on the clean local run and 0.377 seconds on the hosted run. The approved ceiling is 60 seconds. These measurements cover the local issuer and resource server. Actual browser-session propagation across separately deployed BFFs belongs to DJ-06F and DJ-24. [Issuer CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47153725742) · [Application and runtime CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47153725765)

## Reviewer verification

From a fresh checkout, run the following from `src/` with uv 0.12.23 and Docker Compose. Use the supplied disposable services or a dedicated PostgreSQL role allowed to create test databases. [Local setup](../../src/README.md#develop-and-verify)

```sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
uv python install 3.14.8
uv run --locked --group jobs --group issuer --env-file .env ./scripts/check-issuer.sh
uv run --locked --group jobs --env-file .env ./scripts/check.sh
```

The first script runs the immutable-deadline cases before the protocol cases and audits the optional dependencies. The second runs the normal application suite, migration and API compatibility checks. The issuer endpoints are mounted only by `tests.oidc_toolkit.settings`. [Qualification script](../../src/scripts/check-issuer.sh) · [Application checks](../../src/scripts/check.sh)

Human review of DJ-06D is the next decision. Approval unlocks DJ-06E for MFA, passkeys and session lifecycle. DJ-06F owns BFF integration and DJ-06G owns staff assurance. DJ-24 owns real provider, email and BFF qualification. Production issuer activation, real registrations, key provisioning and deployment require separate authorization. [Implementation tracker](../../IMPLEMENTATION_TRACKER.md)
