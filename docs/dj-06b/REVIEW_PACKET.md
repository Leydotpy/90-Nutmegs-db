# DJ-06B review packet

**READY_FOR_REVIEW · Browser registration, verification, login and recovery · 2 December 2026.** Work started on the clean rewrite branch at `1bd1dd0c00cc0ba08771c5b28df699651685fd9e` after the reviewer approved DJ-06A. The implementation is `2e7bbd47cea94bcd2d178521a2a24fce55f294c9`. DJ-06B follows the approved identity decision and the mapped SF-05 requirements in Part I §§24 and 44 and Part II §§42–43. [Implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/1bd1dd0c00cc0ba08771c5b28df699651685fd9e...2e7bbd47cea94bcd2d178521a2a24fce55f294c9) · [Concern brief](../../agents/DJ-06B_account_registration_verification_login_recovery.md)

## Functional evidence

| Acceptance criterion | Observed result |
|---|---|
| Registration, duplicate and mixed-case email | HTML and browser JSON require proof before opening a session. Case, decomposed Unicode and IDNA inputs resolve to one mailbox key. Parallel signups produce one identity, address and pending marker. Known and unknown inputs return the same public challenge. |
| Verification, expiry and fixation | A code is bound to its initiating session. Verification rotates the session ID and deletes the old session row. A different browser, a replay, five incorrect attempts or an expired verification challenge cannot authenticate. |
| Passwords and disabled users | Django rejects weak passwords and upgrades an older PBKDF2 work factor on successful login. Suspension prevents login and invalidates outstanding codes. The public code and reset flows require an active, verified, ordinary account. |
| Passwordless login and recovery | Code attempts are bounded across requests. Two simultaneous submissions produced one success. Both HTML and JSON reset paths changed the password without logging the user in. Expired codes, replays, and earlier challenges in another browser were rejected. Known and unknown reset requests preserve the same response and attempt budget before proof. |
| Change email and ownership | A stale session requires password reauthentication. The old address remains valid until the new mailbox is proved. The verified primary and login key then change in one transaction. Login and reset proofs sent to the old address stop working. Competing signup and change requests, independent SQL-backed writers, canonical-form checks and deferred primary checks all preserve one owner. |
| Central origin, CSRF, redirects and throttling | Unsafe writes require CSRF. An alternate allowed host cannot serve account routes, and a separately trusted web origin cannot submit a credential change. Redirect checks accept local paths and the configured issuer. Shared Valkey applies account and peer limits. Loss of the limiter prevents signup. |
| Privacy and delivery | Request logs and domain events contain no submitted password, mailbox or code in the tested flow. A transaction rollback suppresses email. An SMTP failure emits a redacted event and the public request retains its generic response. A local SMTPUTF8 catcher received the original Unicode recipient over a loopback connection, and the code completed browser verification. |
| Migration and expiry | Fresh PostgreSQL applied allauth account migrations and `identity.0003`. Reversing and reapplying the identity migration preserved a verified user’s UUID, login key and password hash. An existing bootstrap user acquired neither a pending-signup marker nor verified status. Eligible stale public signups were released after seven days. Protected records were retained. |

Django owns the account and session. Allauth owns the verification process, challenge generation and verified email address. The identity adapter, browser forms and boundary supply canonical keys, qualified recipients, exact origins and serialized proof completion. PostgreSQL enforces ownership across Django and allauth writes. Browser interfaces and provisional limits are documented. The product API schema is unchanged. [Source and migration](../../src/domains/identity) · [Acceptance tests](../../src/tests/test_public_accounts.py) · [ADR 0006](../adr/0006-browser-account-proofs.md) · [Client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md#browser-accounts)

## Validation

| Command or check | Result |
|---|---|
| `python manage.py test tests.test_public_accounts --noinput` under test settings | Exit 0. All 25 scoped tests passed against PostgreSQL and Valkey. |
| `src/scripts/check.sh` on a clean detached checkout and a new database | Exit 0. All 96 tests passed, with 81% project statement coverage. Locked installs, dependency consistency, Ruff format and lint, mypy on 62 source files, migrations and drift, Protobuf compatibility, OpenAPI validation and diff, both dependency audits and the scoped secret scan passed. |
| `python3 docs/dj-00/verify.py` and `python3 docs/dj-01/verify.py` | Both exited 0. The source crosswalk, resolver and fixture evidence, 25 contexts, 136 owned concepts and 41 ER relationships verified. |
| `docker compose --env-file src/.env.example -f src/compose.yaml --profile jobs config --quiet` and `git diff HEAD^ HEAD --check` at the implementation commit | Both exited 0. |
| Hosted GitHub Actions run 46987214087 | Passed at the implementation commit. The PostgreSQL suite, local configuration validation, runtime image builds, and migration, outage and recovery smoke tests all passed. |
| Local mail transport | The in-memory mailbox covered ordinary auth tests. A separate disposable aiosmtpd 1.4.6 loopback relay received a real SMTPUTF8 envelope and MIME header for an international mailbox. A CSRF-checked HTML submission completed with the delivered code. |

The versioned runtime uses Django 5.2.19 and django-allauth 65.23.0. The local relay and the hosted service containers are test infrastructure. Actual sender authentication, inbox delivery and provider-specific SMTPUTF8 are part of DJ-24. [Runtime lock](../../src/uv.lock) · [GitHub Actions run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46987214087)

## Reviewer verification

1. Check out the implementation or its review handoff. From `src/`, copy `.env.example` to `.env` on a fresh checkout and start PostgreSQL, cache and broker with `docker compose --profile jobs up -d --wait db cache broker`. Use the locked Python environment described in the local guide. [Local setup](../../src/README.md)
2. Run `uv run --locked --group jobs --env-file .env python manage.py test tests.test_public_accounts --settings=config.settings.test`. For the entire gate, run `uv run --locked --group jobs --env-file .env ./scripts/check.sh`.
3. For a manual check, start a loopback SMTP catcher. Run `uv run --env-file .env python manage.py migrate`, then `GREENFIELD_DEV_SMTP_PORT=1025 uv run --env-file .env python manage.py runserver 127.0.0.1:8010`, choosing the catcher’s port. Open `http://localhost:8010/accounts/signup/`, register a test mailbox and enter the received code in that browser. Sign out, reset the password from `/accounts/password/reset/`, then sign in with the new password.
4. Open `/accounts/email/`, reauthenticate and request a change to a second test mailbox. Verify the second address and confirm the old address can no longer sign in. A used code and a code submitted from a fresh browser must fail.

## Rollback and next concerns

Stop account writes and take a database backup before a deployment rollback. A code rollback can retain the additive schema. On a disposable database, `python manage.py migrate identity 0002_account_foundation` removes the new guards and pending-signup marker table. Preserve pending markers before reversing a populated database. Retain allauth address rows and verification evidence. Reapply with `python manage.py migrate`. Rehearsal used only disposable databases. [Migration](../../src/domains/identity/migrations/0003_public_accounts.py)

DJ-05 remains available for separate review. Approval of DJ-06B makes DJ-06C and DJ-06D eligible. DJ-06C comes first in programme order. DJ-24 owns real mail-provider qualification and DJ-25 owns operational tuning. The reviewer grants DJ-06B approval in the implementation tracker.
