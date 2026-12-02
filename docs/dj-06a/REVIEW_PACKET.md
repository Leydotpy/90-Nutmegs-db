# DJ-06A review packet

**READY_FOR_REVIEW · Canonical user and Django Auth foundation · 2 December 2026.** DJ-02 and DJ-03 had human approval before work began on 1 December. The clean base was `4ad8ddb25d268a7d1c2a85b264753f56ae621d50` on `rewrite/django-greenfield`. The implementation is `751d13086dedf5e8402e57741375062526b43950`. [Implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/4ad8ddb25d268a7d1c2a85b264753f56ae621d50...751d13086dedf5e8402e57741375062526b43950) · [Concern brief](../../agents/DJ-06A_canonical_user_and_django_auth_foundation.md)

Django owns account identity, status and platform authorization. DJ-06A extends the bootstrap with an optional profile, explicit status service, restricted audit evidence and lookup by an already verified issuer and subject. The work follows the mapped SF-05 requirements in Part I §§24 and 44 and Part II §§42–43, and the approved native identity and data lifecycle decisions. [Identity architecture](../IDENTITY_ARCHITECTURE.md) · [Client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md) · [Historical crosswalk](../TRACEABILITY.md)

## Acceptance evidence

| Requirement | Observed behavior |
|---|---|
| Fresh installation and bootstrap upgrade | A fresh PostgreSQL database applied the full migration graph. A second database was created and populated with the actual DJ-02 checkout at `0d2499f`, then upgraded. Two user UUIDs, email keys, password-hash digests, staff, superuser and active flags, group membership and a Django admin foreign key matched before and after. Profiles and status history started empty. [Migration](../../src/domains/identity/migrations/0002_account_foundation.py) · [Upgrade regression](../../src/tests/test_account_foundation.py) |
| One swappable user and unique canonical login | `AUTH_USER_MODEL` resolves to `identity.User`. Physical foreign keys from the profile, admin log and authorization join tables target its UUID. Two concurrent connections inserting equivalent Unicode/IDNA email addresses produced one account. Dots and plus tags remain distinct. The application lock and installed distributions contained no Clerk package. [Bootstrap and concurrency tests](../../src/tests/test_identity.py) · [Isolation tests](../../src/tests/test_isolation.py) |
| Stable subject through email change | The installed django-allauth 65.23.0 adapter emitted the same immutable UUID subject for the three client fixtures. Changing the email and assigning the former address to a different user preserved both identities. Wrong issuer, alternate UUID text, foreign social identifier, unknown UUID and suspension all failed lookup. A valid subject required one indexed user lookup. The `openid`-only claims contained just `sub`. [Live selector](../../src/domains/identity/selectors.py) · [Isolated allauth probe](../../src/tests/oidc_subject_probe.py) |
| Disabled users denied | The next admin request from an existing Django session lost access after suspension. Password authentication, backend user resolution, profile edits and issuer subject resolution also denied access. A later authorized activation restored eligibility while preserving the account UUID. [Foundation tests](../../src/tests/test_account_foundation.py) |
| Profile data and platform permissions stay separate | The profile has an owner, display name and optional IANA time zone. Changing it or using a staff-looking email conferred no role. A delegated operator needed active staff status and an explicit Django permission. Group permission removal took effect even with an old operator object. Self-directed transitions, anonymous and unsaved actors, and delegated changes to staff accounts were denied. Tenant access belongs to the domain that owns the resource. [Status and profile services](../../src/domains/identity/services.py) |
| Audited and retry-safe transitions | Two concurrent suspensions produced one audit record. A failed transaction rolled back both the record and status. A stale full model save or a bulk update could not reverse a decision without matching audit evidence. A mixed-authority batch in the development admin rolled back. Audit fields contain UUIDs, a bounded action and time. Denials produce a redacted log event. [Database guard](../../src/domains/identity/migrations/0002_account_foundation.py) · [Admin actions](../../src/domains/identity/admin.py) |

## Verification

| Check | Result |
|---|---|
| `src/scripts/check.sh` on a clean checkout of `751d130` | Exit 0. CPython 3.14.8, PostgreSQL 17.12 and Valkey 8.1.12. All 71 tests passed in 59.862 seconds, with 78% total statement coverage. Both locked environments installed, Ruff passed, mypy checked 53 source files, migrations applied with no drift, generated OpenAPI and v1 bindings matched, both advisory scans found no known vulnerabilities, and the scoped secret scan passed. |
| GitHub Actions on `751d130` | Passed. All 71 tests ran in 50.294 seconds. The runner built the web, worker and events images and passed the TLS, role isolation, health, dependency recovery and shutdown smoke checks. [Hosted run and logs](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46848255930) |
| `python manage.py test tests.test_account_foundation tests.test_identity` | Exit 0. All 19 identity tests passed, including the 8 existing bootstrap tests. The suite uses real PostgreSQL transactions, Django password hashing, the development admin and the installed allauth subject hooks. Synthetic account and operator factories live only in the tests. |
| Two-checkout upgrade and reversal on a dedicated database | Exit 0. DJ-02 `python manage.py migrate --noinput`, seed, DJ-06A `migrate --noinput` and reconcile. After a status change, `migrate identity 0001 --noinput` retained the effective flag and removed the dedicated permission. `migrate identity --noinput` and `migrate --check` succeeded. The prior grant was absent after reapplication. |
| PostgreSQL `EXPLAIN (COSTS OFF)` on the upgraded database | Exit 0. The active-user lookup used `identity_user_pkey`. The latest status decision used `identity_status_latest` with a one-row limit. |
| Historical, design and compatibility checks | `python3 docs/dj-00/verify.py`, `python3 docs/dj-01/verify.py`, Compose configuration validation and `git diff --check 4ad8ddb..751d130` exited 0. The original user migration, OpenAPI schema and v1 wire contracts matched their base revisions. |

## Reviewer steps

1. Use a checkout of the implementation or its published handoff, Docker Compose and uv 0.12.23. Run the following from the repository root against a dedicated local database. The full check exercises PostgreSQL, disposable brokers, contract comparison and the installed dependency locks.

   ~~~sh
   cd src
   cp -n .env.example .env
   docker compose --profile jobs up -d --wait db cache broker
   uv python install 3.14.8
   uv sync --locked --group jobs
   CONTRACT_BASE_REV=4ad8ddb25d268a7d1c2a85b264753f56ae621d50 \
     uv run --locked --group jobs --env-file .env ./scripts/check.sh
   ~~~

2. Rerun the identity tests by name to inspect the upgrade, concurrency, permissions and session results. The allauth probe uses synthetic listener, studio and admin client objects in an isolated process against the PostgreSQL test database.

   ~~~sh
   DJANGO_SETTINGS_MODULE=config.settings.test uv run --locked --group jobs --env-file .env \
     python manage.py test tests.test_account_foundation tests.test_identity -v 2
   docker compose --profile jobs down
   ~~~

3. Review the subject mapping, status operator permission and audit retention with the identity owners. The run verified framework hooks and Django sessions. OIDC authorization and token flows, upstream sign-in, three real BFFs, and global session revocation retain their own qualification gates. [Client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md) · [Account foundation](../IDENTITY_ARCHITECTURE.md)

## Data, rollback and remaining work

The additive migration introduces two identity-owned tables, a custom Django permission and a PostgreSQL status guard. Status authority remains on `User.is_active`. Privileged writes persist the operator UUID, account UUID, action, timestamp, sequence and correlation UUID. Restrict direct audit writes and reads to the appropriate roles and apply the 365-day privileged-audit policy. DJ-06H owns lifecycle events, erasure and revocation. [Data lifecycle](../adr/0004-data-lifecycle.md)

For an application rollback, pause status and profile writes, preserve the database and restore the prior image. An older writer attempting an unaudited status change will be rejected by the guard. Retain suspension decisions and restricted audit evidence. Reversing `identity.0002` removes the profile and audit tables, the guard and its custom permission grants. Use schema reversal only on an empty disposable database or after an approved data disposition. Recheck privileges before re-enabling writes.

DJ-06B owns registration, email verification, login and recovery. DJ-06D owns the installed issuer's end-to-end OIDC qualification. DJ-06G owns the production staff assurance boundary. DJ-05 and DJ-06A await human review. DJ-06B becomes eligible when the reviewer approves DJ-06A.
