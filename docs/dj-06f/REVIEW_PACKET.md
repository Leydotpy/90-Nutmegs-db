# DJ-06F review packet

**READY_FOR_REVIEW** · Multi-application SSO and Next.js BFF contracts · 5 December 2026

The reviewer approved DJ-06E, completing the DJ-06C/D/E prerequisites. This concern started on `rewrite/django-greenfield` at `fb81d9bdb4d39645ebd7c0729592b649f7b97b86`. The historical SF-05 account journeys supply the mapped product requirements. ADRs 0002, 0008 and 0009 govern the identity, issuer and recovery boundaries. [Concern](../../agents/DJ-06F_multi_application_sso_and_nextjs_bff_contracts.md) · [Tracker](../../IMPLEMENTATION_TRACKER.md)

## Scope and ownership

The implementation is a qualification profile with three confidential registrations and four HTTPS origins. The Next.js integration guide gives each pack its route contract, public response examples, resource, cookie, error handling and central account flows. The Python reference BFF uses OAuthlib 4.0.1 and PyJWT 2.15.1. The backchannel uses urllib3 2.8.0 with certificate and hostname verification and bounded connect/read timeouts. The local issuer runs Django 5.2.19, Django OAuth Toolkit 3.4.1 and the approved allauth 65.23.1+nutmegs.2 qualification build. The browser uses Playwright 1.65.3 and Chromium. [Frontend guide](../../contracts/bff/v1/README.md) · [Examples](../../contracts/bff/v1/examples.json) · [Implementation](../../src/tests/bff)

Each RP owns its transaction, protected server-side session and credentials. Django owns the verified account, device, MFA proof and grant family. The Listener binding adapter uses PostgreSQL for immutable guest ownership. The two predecessor extension points select the RP fixture and calculate each grant's deadline before the original insert. The Admin profile requests `openid` only and requires a live staff account plus fresh issuer-recorded MFA. The staff-assurance deadline can shorten the grant at issuance. The database continues to reject later edits to its origin or expiry.

## Acceptance evidence

| Criterion | Evidence |
|---|---|
| Same user and central SSO | Chromium visits all three HTTPS origins and submits the central login once. The same provisioned test user consents to three distinct clients. Each callback receives the same immutable subject. Studio asks for consent without another password or registration. |
| Independent cookies and credentials | Chromium checks each origin's cookie jar, flags, JavaScript-visible cookies and browser storage. Token, UserInfo, JWKS and revocation traffic travel over the server backchannel. An RP cookie presented to another RP gives no access. Django rejects foreign-resource access. |
| Login integrity and guest rotation | Tests cover wrong, repeated and expired state, incorrect issuer, nonce and verifier, CSRF and foreign Origin, unsafe return paths and simultaneous callbacks. One racing callback rotates the session. The losing response cannot clear the winning cookie. An issued Listener reference binds to one verified owner. Repetition is idempotent. Injecting an owner, using another client or claiming another user's reference fails. |
| Renewal and outage | Four simultaneous requests on a due session cause one real issuer rotation. A deliberately lost response after a successful issuer rotation exercises ambiguous delivery. The BFF revokes the family with its known ancestor. A separate simulated revocation outage denies local access and allows safe logout retry. |
| Local and global sign-out | Local sign-out revokes only the initiating family. The other RP and issuer can still serve the user. Global sign-out uses central confirmation, a CSRF-protected POST, an exact logout callback and matching state. The other BFF and Django resource reject the next authenticated use. |
| Admin boundary | An ordinary user and a staff user with only password proof receive 403 at Admin authorization. A provisioned, verified staff user explicitly reauthenticates with a real TOTP. The resulting identity-only grant returns 403 at the Admin resource. Stale proof, removed staff status and a removed authenticator all deny further use. |

The browser uses real TLS with a disposable certificate pinned to this run. Both provider and BFF run in the test process, with independent RP vaults and real HTTPS backchannel requests. The hosted and local tests use PostgreSQL and Valkey. Happy-path token exchange, signatures, MFA, revocation and the browser are real. The two outage tests deliberately lose a response or fail a revocation call. The protected in-memory session store and fixture-provisioned user are qualification components. Distributed Next.js stores, deployed frontend packs and real Google/Apple or email delivery are DJ-24 gates. DJ-06G owns privileged authorization. DJ-15 owns queue and library data.

## Migration, privacy and rollback

Only the qualification profile installs `bff.0001_initial`. It holds grant-to-factor links and digests of seven-day Listener references. User identity comes from the resource-bound access token. The anonymous cookie, raw guest reference, CSRF proof and bearer credentials cannot be substituted for an account ID. The process-private vault discards expired sessions and credentials. The issuer's existing device, account and grant checks apply to every protected use.

Stop qualification traffic and dispose of the private BFF stores before reverting. On a retained qualification database, reverse the BFF migration, then use the predecessor profile with its Admin registration disabled. The rollback test drops and reapplies the two tables, retains the account and independent Listener grant, and verifies the old Admin credential cannot regain assurance. A disposable database can be discarded directly. Product schemas, external packs and production registrations have their separate activation gates. [Migration](../../src/tests/bff/migrations/0001_initial.py)

## Verification results

The clean checkout and GitHub tested `dd13be556f26b3837e0f55f1541400e34e1eb568`. Local runs used Python 3.14.8, Chromium 154.0.8037.57, PostgreSQL 17.12 and Valkey 8.1.12. Each suite used a dedicated database and cache namespace. All 169 tests passed. [Immutable implementation](https://github.com/Leydotpy/90-Nutmegs-db/tree/dd13be556f26b3837e0f55f1541400e34e1eb568/src/tests/bff) · [Change from the approved base](https://github.com/Leydotpy/90-Nutmegs-db/compare/fb81d9bdb4d39645ebd7c0729592b649f7b97b86...dd13be556f26b3837e0f55f1541400e34e1eb568)

| Command or check | Result |
|---|---|
| `src/scripts/check-mfa.sh bff` | Exit 0. All 15 cases passed, including both Chromium flows and PostgreSQL rollback. Six profile modules passed mypy. Package consistency, Django checks and migration drift passed. The clean run measured 0.889 seconds from the central logout POST to denial of protected use, within the 60-second ceiling. |
| `src/scripts/check-mfa.sh all` | Exit 0. All 11 MFA/device/browser cases and ten recovery/storage cases passed. The qualification dependency audit passed. |
| `src/scripts/check-issuer.sh` | Exit 0. Four lifetime and 12 protocol cases passed, including the original disabled Admin profile. The issuer dependency audit passed. |
| `src/scripts/check.sh` | Exit 0. All 117 application tests passed at 82% coverage. Formatting, lint, mypy, migration, contract and OpenAPI checks, both dependency audits and the scoped secret scan passed. GitHub also built all three runtime images and passed the database outage and recovery check. |
| Repository checks | Both `python docs/dj-00/verify.py` and `python docs/dj-01/verify.py` exited 0. Compose configuration, the changed-document links, all eight JSON examples and `git diff fb81d9b HEAD --check` passed. The default Django profile resolved account login with upstream allauth 65.23.1 and excluded the BFF/issuer routes and qualification models. |

[SSO, MFA and recovery CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47538353968) · [Issuer CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47538353888) · [Application and runtime CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47538353884)

DJ-05 and DJ-06F await human review. The remaining 29 concerns await prerequisites. Approval of DJ-06F makes DJ-06G eligible.

## Reviewer verification

From `src/` in a fresh checkout, use uv 0.12.23, Python 3.14.8, Chromium or Google Chrome, and disposable PostgreSQL 17.12 and Valkey 8.1.12. Start the local services and export their development connection settings.

```sh
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
set -a
. ./.env
set +a
uv python install 3.14.8
./scripts/check-mfa.sh bff
```

The script rebuilds the approved recovery provider in a disposable environment, checks dependencies and types, verifies migration drift, then runs the contract, browser and rollback cases. Inspect the single login POST, three client-specific cookie jars, the intentionally denied Admin resource and the printed time from central logout confirmation to denied use. Run `./scripts/check-mfa.sh all`, `./scripts/check-issuer.sh` and `./scripts/check.sh` for the predecessor and application gates. [Browser case](../../src/tests/bff/browser_checks.py) · [Contract and rollback cases](../../src/tests/bff/checks.py)

Chromium also exercises the native allauth password form. An initial run returned 403 when the browser sent a null Origin on form navigation. The account boundary now sets a same-origin referrer policy on the successful HTML login page. The native POST retains its issuer Origin, external destinations receive no login referrer, and CSRF and origin checks still apply. Callback, recovery and headless responses retain their stricter referrer policy. [Account boundary](../../src/domains/identity/browser.py)
