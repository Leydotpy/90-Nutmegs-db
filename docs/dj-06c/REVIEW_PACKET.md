# DJ-06C review packet

**READY_FOR_REVIEW · Social authentication and secure account linking · 3 December 2026.** The reviewer approved DJ-06B and instructed the programme to proceed. DJ-06C started on `rewrite/django-greenfield` at `0080d75225230c9f2e2e957feb29d855d3d343dc`. The implementation commit is `529af8818f6580309fb2898a0510115ce77effcc`. The applicable historical requirements are SF-05, Part I §§24 and 44 and Part II §§42–43, as reconciled with the native Django identity decision. [Implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/0080d75225230c9f2e2e957feb29d855d3d343dc...529af8818f6580309fb2898a0510115ce77effcc) · [Concern](../../agents/DJ-06C_social_authentication_and_secure_account_linking.md) · [Identity architecture](../IDENTITY_ARCHITECTURE.md#upstream-social-identity-in-dj-06c)

## What the reviewer can verify

| Acceptance criterion | Observed outcome |
|---|---|
| New and repeat sign-in | A new Google subject with a verified, unused email created one ordinary Django user and verified primary address. A later sign-in with the same subject and a different email returned to the original user. Apple accepted a verified private-relay address and recognized the returning subject when Apple omitted the email. |
| Email collisions, missing email and takeover attempts | Matching an existing email did not sign a new subject in or connect it. An unverified or missing email produced the same local verification and recovery guidance. Identical subject strings from Google and Apple occupied separate namespaces. Concurrent signups with one subject and an international mailbox resolved to one verified account. |
| Linking and unlinking | Both the HTML account page and browser API required an explicit operation and recent local password reauthentication. The callback checked the initiating owner again. Another account could neither obtain nor remove a claimed binding. The last viable sign-in method was protected. A social-only user completed verified-mail recovery, set a password, reauthenticated and then removed the provider. |
| Concurrent ownership and notifications | Two owners competing for one subject produced one connection and one conflict. Two sessions connecting the same subject to the same local account produced one binding and one notification. The successful requests and notification disclosed none of the tested codes, nonces or provider tokens. |
| Callback integrity and replay | The installed provider clients checked signed responses against generated provider keys. Invalid signatures, issuer, audience, authorized party, nonce and expiry were rejected. Expired, repeated, cross-provider and cross-browser callback state failed. Google checked S256 PKCE. The Apple browser POST carried a code through a fixed redirect, and the fixture verified the server's signed ES256 client assertion. |
| Client separation and request controls | Listener, Studio and Admin hosts could not initiate or receive central social callbacks. Unregistered return destinations and a changed central client registration failed. CSRF protected initiation and management. The shared limiter throttled repeated starts. Signed-in, suspended and privileged accounts followed the public-flow access rules. |
| Failure and configuration | A consent denial ended the attempt. A simulated timeout or upstream 5xx returned a retryable 503. A fresh attempt succeeded after recovery. Incomplete registration failed closed. A locally reauthenticated owner could remove a previously connected provider after the operator disabled it. |
| Persistence and migration | PostgreSQL rejected a duplicate subject, an in-place owner transfer, profile metadata, provider tokens and database-managed registrations. Reversing and reapplying the identity migration preserved the binding, local user ID and verified address, and restored the database guards. |

Django owns the canonical user, local account decisions, session and notifications. Django-allauth 65.23.0 supplies the Google and Apple code clients, account binding model, state and provider key verification. PyJWT 2.15.1 and the pinned cryptography library perform signature checks. The browser contract describes the endpoints, status codes and registration checklist for Listener, Studio and Admin. The product OpenAPI and Protobuf compatibility checks run separately. [Decision and rollback](../adr/0007-upstream-social-identity.md) · [Identity source](../../src/domains/identity) · [Registration configuration](../../src/config/social.py) · [Browser and provider contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md#social-accounts) · [Scoped tests](../../src/tests/test_social_accounts.py)

## Validation

| Command or environment | Evidence |
|---|---|
| `python manage.py test tests.test_social_accounts --settings=config.settings.test` | Exit 0. All 21 scoped tests passed on PostgreSQL and Valkey. |
| `src/scripts/check.sh` | Exit 0 on the detached implementation commit with a new PostgreSQL database. All 117 tests passed in 90.077 seconds, with 83% project statement coverage. Both lockfiles, dependency consistency, Ruff, mypy on 66 source files, migrations and drift, Protobuf compatibility, OpenAPI validation and diff, both dependency audits and the scoped secret scan passed. |
| `python3 docs/dj-00/verify.py` and `python3 docs/dj-01/verify.py` | Both exited 0. The historical crosswalk and resolver, inventory and fixture relationships verified. The design check verified 25 acyclic contexts, 136 singly owned concepts and 41 ER relationships. |
| `docker compose --env-file src/.env.example -f src/compose.yaml --profile jobs config --quiet` and `git diff HEAD^ HEAD --check` | Both exited 0 at the implementation commit. |
| [GitHub Actions run 47041732332](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47041732332) | Passed at the implementation commit with PostgreSQL 17.12 and Valkey 8.1.12. All 117 tests passed in 75.499 seconds. The Compose configuration, web, jobs and event image builds, and the migration and service outage/recovery smoke checks passed. |
| Central HTML entry point | With both fixture registrations enabled, `/accounts/login/` returned 200 and contained both provider links. With registrations absent, local login returned 200 and both provider start URLs returned 404. |

The scoped harness substitutes the outgoing HTTP transport. Requests still pass through the installed Google and Apple clients with generated signing keys, real signature verification, Django sessions and database transactions. The fixtures use disposable registrations and users. DJ-24 owns real provider sandbox sign-in, consent, callback registration, relay mail, key rotation and outage recovery. DJ-06D/F own downstream OIDC and BFF sessions, and DJ-06G owns staff access. These tests validate the central boundary. [Fixture transport](../../src/tests/social_provider_fixture.py) · [Locked versions](../../src/uv.lock)

## Reviewer verification

1. On a fresh checkout, run the following commands from `src/`. The project uses uv 0.12.23 and Python 3.14.8. The scoped test provides its own provider registrations and keys. [Local setup](../../src/README.md#develop-and-verify)

   ```sh
   cp -n .env.example .env
   docker compose --profile jobs up -d --wait db cache broker
   uv python install 3.14.8
   uv sync --locked --group jobs
   uv run --locked --group jobs --env-file .env python manage.py test tests.test_social_accounts --settings=config.settings.test
   ```

2. To repeat the full gate in the same checkout, run `uv run --locked --group jobs --env-file .env ./scripts/check.sh`. It creates a separate Django test database. For individual cases, append the class and test method to the module name in the scoped command. [Test cases](../../src/tests/test_social_accounts.py)
3. Review the two central provider callback URLs and the independent Listener, Studio and Admin registration instructions. To inspect disabled-provider behavior locally, migrate the development database and start the server as documented. With both registrations absent, `/accounts/google/login/` and `/accounts/apple/login/` return 404. Confirm the local account pages still load at `http://localhost:8010/accounts/login/`. [Registration checklist](../../contracts/IDENTITY_CLIENT_CONTRACT.md#provider-registration-checklist)

## Data, rollback and follow-up

Production registrations belong in the web process's secret configuration. The binding stores a provider name, subject, local user foreign key and allauth timestamps. Only the owner can list connections. Provider tokens and raw claims have no persistent storage in this flow. Ingress operators must also redact callback queries and request bodies. Disabling a registration stops new upstream sign-ins. Verified local recovery remains available to eligible ordinary accounts. [Security and operations](../adr/0007-upstream-social-identity.md#data-recovery-and-rollback)

For a schema rollback, stop social writes and back up bindings before changing the application version. On a disposable PostgreSQL database, `python manage.py migrate identity 0003_public_accounts` removes the added guards. `python manage.py migrate` reapplies them. The acceptance test exercises that sequence with an existing user and binding. Reversing allauth's own `socialaccount` migrations drops its tables and requires separate data preservation. The approved historical code and database were outside this operation. [Migration](../../src/domains/identity/migrations/0004_social_identity.py)

DJ-06D is independently eligible through approved DJ-04 and DJ-06B. DJ-05 retains its separate review. The human reviewer records approval of DJ-06C in the implementation tracker. [Programme status](../../IMPLEMENTATION_TRACKER.md)
