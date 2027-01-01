# DJ-12 review packet · plans, memberships, subscriptions and entitlements

## Decision and evidence

**READY_FOR_REVIEW · 1 January 2027 · Human approval pending.** The reviewer approved DJ-11 at [the previous checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/ddce52ad5129209d37507d7d7184c93353716d5f). The [tracking commit](https://github.com/Leydotpy/90-Nutmegs-db/commit/74fc386e01d5b6b235c79976057cb9ac77316ac1) recorded the decision and began DJ-12, the only newly eligible concern. DJ-06, DJ-07 and DJ-11 are approved. See the [implementation tracker](../../IMPLEMENTATION_TRACKER.md) and [DJ-12 brief](../../agents/DJ-12_plans_memberships_subscriptions_and_entitlements.md).

- Branch `rewrite/django-greenfield`. Baseline `ddce52ad5129209d37507d7d7184c93353716d5f`. [Source result](https://github.com/Leydotpy/90-Nutmegs-db/commit/6e378409f4dc788ab5775f8f129ead8f2f00f8b0) at `6e378409f4dc788ab5775f8f129ead8f2f00f8b0`. [Review the diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/ddce52ad5129209d37507d7d7184c93353716d5f...6e378409f4dc788ab5775f8f129ead8f2f00f8b0). The final documentation commit adds this packet, [access and integration guidance](ACCESS.md) and the tracker update.
- The cloud executor failed during provisioning. The GitHub connector supplied exact parent comparisons, non-forced branch updates and file readback. No local worktree was accessible for inspection or changed. GitHub Actions ran against disposable services. The historical SF and amendment review branches matched their pinned revisions. No live database, deployment or other project changed.
- [Traceability](../TRACEABILITY.md) and the [source map](../SOURCE_SECTION_MAP.md) limited the historical review at `9c7c94e595c127f035e5a5a5043f5e22df627bf6` to SF-07, SF-08, SF-19 and SF-39. Mapped requirements were Part I §§15, 16, 23, 35.5, 37 and §50 phases 5 and 13, and Part II §§3.2, 8, 21–23, 41 and phase 11. The [domain model](../dj-01/DOMAIN_MODEL.md), [identity contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md), [ADR 0002](../adr/0002-identity-and-tenancy.md), [ADR 0004](../adr/0004-data-lifecycle.md), [ADR 0005](../adr/0005-media-and-jobs.md) and [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) govern this scope. EC-ADR-10 through EC-ADR-19 remain proposals.

## Implementation and ownership

Paths below are under `src/`. The final comparison leaves existing migrations, identity implementation, DJ-04/05 definitions, generated contracts, public OpenAPI, lockfiles, workflow files and the validation script unchanged. No legacy imports or migration copies were added.

| Files | Owner and change |
|---|---|
| `domains/commerce/__init__.py`, `models.py`, `migrations/__init__.py`, `0001_initial.py`, `0002_guards.py` | Seven commerce tables. Constraints, source and retry uniqueness, scoped product links, immutable prices and audit, terminal-state and publication guards. |
| `domains/commerce/authority.py`, `products.py`, `memberships.py`, `records.py`, `policy.py` | Live operator checks, commercial catalogue, bundles, period transitions, direct grants, revocation, audit receipts and the single product decision. |
| `domains/content/selectors.py`, `services.py` | Reuse the published-parent and timing checks. Call a supplied commercial check during plan-dependent release. Missing checks deny. |
| `domains/creators/authority.py`, `editorial.py`, `api/v1/creators.py` | Add a stepped-up owner-only commercial scope. Permit reviewed premium drafts with appropriate metadata and run the commercial check for plan-based publication. |
| `config/settings/base.py`, `config/publish_catalogue.py` | Register commerce and pass the same commercial check into platform and Studio scheduled releases. |
| `domains/media/delivery.py`, `api/v1/commerce.py` | Resolve a verified representation, enforce exact scope before and after signing, project the existing v1 control command, and expose private application functions for decisions, membership pages and delivery. |
| `tests/test_identity.py`, `tests/test_isolation.py` | Extend the expected schema inventory and validate migration ancestry and package location. |
| `tests/test_commerce.py`, `tests/test_access.py`, `tests/test_commercial_platform.py`, `tests/test_delivery.py` | Add 39 PostgreSQL and application contract tests. |

## Acceptance evidence

| Requirement | Test evidence |
|---|---|
| Money, history, concurrency and rollback | [11 commerce tests](../../src/tests/test_commerce.py) cover minor units, invalid currency, price retirement, immutable rows, operator limits, competing first deliveries, concurrent transitions, retry conflicts, stale events, bounded grace, terminal states, grant history, manual award limits and migration reversal. |
| Canonical access policy | [16 policy tests](../../src/tests/test_access.py) cover public, guest and free users, fan and pro combinations, trials, pauses, grace, cancellation, expiry, direct grants, early windows, previews, transfers and multi-show bundles. Staff, creator status, login and an editorial topic named Premium grant no paid rights. A representative successful stream decision uses at most ten queries. |
| Publication and GF-A4 | The policy tests check stale and absent rules, a retired plan holding a scheduled release, a successful single release, and denial of sponsor and participation rights while programme playback remains eligible. Device, audience, action and resource checks operate independently of storage availability. |
| Platform authority | [One platform workflow](../../src/tests/test_commercial_platform.py) checks separate billing and product permissions, rejection of tenant management, an explicit platform plan rule, authorized publication and loss of provider proof. |
| Protected delivery | [11 delivery tests](../../src/tests/test_delivery.py) cover exact v1 use and object, guest preview limits, device-specific download, separate ad-free access, wrong tenant, unreviewed master, disabled signer, bad replies, logout, withdrawal or revocation during signing, redacted projections and cursor isolation. A tested membership page uses at most five queries. |

## Validation and results

GitHub Actions ran on Ubuntu 26.04 with CPython 3.14.8, Django 5.2.20, uv 0.12.23, PostgreSQL 17.12 and separate Valkey 8.1.12 cache and broker services. **375 tests passed** across application, issuer and staff suites. The total counts each suite once and includes all 39 DJ-12 cases. No test skip was reported. The listed commands exited 0. The focused job subsequently failed in a separate regression check, detailed below. Paths are relative to `src/`.

| Evidence | Commands | Outcome |
|---|---|---|
| [Focused tests](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53165155980) · `ea91021` | `git -C .. diff --check ddce52ad5129209d37507d7d7184c93353716d5f HEAD` and `uv run --locked --group jobs python manage.py test tests.test_commerce tests.test_access tests.test_delivery tests.test_commercial_platform --noinput` | 39 focused tests passed. The following commit restored the original validation script byte for byte. |
| [Final source](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53165730951) · `6e37840` | [`./scripts/check.sh`](../../src/scripts/check.sh) with the CI comparison base | 297 application tests and 88% statement coverage overall. Access policy reached 97%, the v1 commerce module 94% and media delivery 93%. Locked installs, pip check, Ruff format and lint, mypy, v1 descriptor and binding compatibility, Git whitespace, Django checks, clean migrations, migration drift, OpenAPI validation and comparison, three strict hashed dependency audits and scoped secret scan passed. |
| Same final run | `docker compose --profile jobs --env-file .env.example config --quiet`, the three [workflow builds](../../.github/workflows/django-greenfield.yml), event transport import checks and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci` | Web, worker and events builds passed. Smoke checks included pre-migration readiness, worker heartbeat, broker outage, cache and database loss and recovery, and shutdown. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53139281176) · `a9cf030` | `./scripts/check-issuer.sh` | 4 grant deadline and 13 issuer protocol tests passed. |
| [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53139281139) · `a9cf030` | `./scripts/check-mfa.sh` with `controls`, `storage`, `bff`, `staff` and `lifecycle` | 11 + 10 + 15 + 20 + 5 = 61 tests passed. The two path-filtered identity workflows ran at the last configuration change. Identity, configuration and migration files remained unchanged afterwards. |

### Earlier runs and corrections

These diagnostic jobs exited 1. No test or validation gate was removed to resolve a failure.

- [Django schema preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53138086315) used `call_command("makemigrations", "commerce", dry_run=True, verbosity=3)`. Ruff reported formatting changes. [Registration](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53138289839) applied both migrations and flagged operator formatting.
- [The first ten commerce tests](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53138573337) passed. Explicit platform and tenant query conditions fixed three nullable organization lookup type errors. The [24-test run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53138975700) caught the fixture trying to suspend an account via direct update. It now uses the existing audited status command. Removed an unused import and applied formatting.
- [All 33 initial access and delivery tests](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53139281181) passed with four format differences. The [expanded 39-test run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53139568545) caught a shared fixture whose Studio media editor shadowed the platform editor method. The isolated platform editor now has its own name. Ruff changes were applied. The catalogue continues to reject a Studio principal for platform publication.
- The [focused job](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53165155980) and the [first standard run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53165371067) each reported one failure among 297 application tests. The new isolation test looked for migration tuples in a set of app names. The correction retains full graph nodes for exact content, creator and swappable user checks and separately extracts names for excluded domains. Only the isolation test changed after the standard script was restored.

## Data integrity, privacy and rollback

- `commerce.0001_initial` depends on `content.0004_organization_publication`, `creators.0002_guards` and the swappable Django user. `commerce.0002_guards` adds PostgreSQL checks for history, plan association and release. There is no data import or rewrite. The [historical mapping](ACCESS.md#historical-mapping-for-dj-23) covers the membership wrapper, old prices, entitlements, offline evidence and category separation.
- Inspect price terms, membership periods, commercial changes and direct grants only under authorized access. Scope receipts to an actor or trusted source, retain audit evidence in the write transaction and keep raw provider data and credentials out of events and logs. The decision is derived from authoritative state. Removing permission, suspending a user or revoking a grant requires no cache flush. Plan rules for a previous stewardship fail closed after transfer. Reconcile existing customer rights before enabling another steward's products.
- On rollback stop protected distribution, commercial changes and the scheduler. Deny new issuance, invalidate any outstanding grants where supported, isolate projections and take a database snapshot. Reconcile open schedules, active periods, refunds and entitlement history. For populated environments retain the additive tables and triggers and roll forward with a correction, or run the prior application with plan-dependent and protected workflows disabled. Never delete populated commercial history to reverse the schema.
- On an empty disposable database inspect `python manage.py migrate commerce zero --plan` before reversal. `CommerceSchemaTests` reverses the empty app, reapplies graph leaves and checks that a populated reversal is refused without losing the plan. Deployment still needs representative lock measurements, retention decisions and a recovery drill.

## Integration evidence and remaining limits

Real local evidence covers the database, Django services, established identity qualification profiles, serializer and protobuf types, packaging and runtime tests. The commerce tests simulate trusted Listener and Studio grant lookups, the reviewed platform factor lookup, verified source periods, target eligibility, storage and the signing edge. Live billing, actual BFF credentials, protected CDN delivery, production device revocation, private HLS, payment sandbox, migration ETL, load, restore and deployment were not run. They belong to their later gates. No production fake or automatic entitlement from checkout is enabled.

[GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) is verified here at the Django product boundary. The [v1 registry](../../contracts/v1/README.md) supplies the storage command. Its object and use fields do not independently enforce all audience, device or product restrictions. DJ-24 must demonstrate these protections with real providers and BFFs. Unsupported delivery stays closed. A URL already returned can survive revocation until its expiry, capped here at five minutes or one minute for a preview. No new event, external queue or dependency on the unfinished live runtime was introduced.

DJ-13 owns verified billing events, financial effects, currency conversion and the provider sandbox. DJ-14, DJ-16, DJ-17, DJ-20, DJ-21 and DJ-22 consumers must re-evaluate the exact requested action before releasing data or issuing authority. DJ-22A owns device and offline enforcement. DJ-23 owns historical reconciliation. DJ-25 owns operational and privacy qualification. DJ-26 retains release and rollback approval. No blocker remains for review of this local implementation.

## Reviewer verification

1. Inspect the linked source diff and confirm the two tracker rows changed are DJ-11 and DJ-12. Check that membership benefits use stable product and action codes and the current tenant. Review the initial currency list, direct upgrade scope, exclusive period ends, grace behavior, independent eligibility checks and expiry ceilings.
2. Use a clean checkout with history and disposable PostgreSQL and Valkey services. Set the test database, cache and broker environment variables from the [application workflow](../../.github/workflows/django-greenfield.yml). From `src/` run the following.

```sh
export DJANGO_SETTINGS_MODULE=config.settings.test
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_commerce tests.test_access tests.test_delivery tests.test_commercial_platform --verbosity 2 --noinput
CONTRACT_BASE_REV=ddce52ad5129209d37507d7d7184c93353716d5f ./scripts/check.sh
```

3. Verify that a duplicate period produces one subscription and receipt, competing changes have one winner, a held schedule remains unpublished and a transfer loses the prior commercial authority. Confirm that a replay does not resurrect a revoked grant.
4. Inspect the signing tests for strict action, derivative and audience checks, bounded deadlines, no network I/O during transactions, no-store responses and denial if authority changes during signing. Review the [issuer](../../.github/workflows/issuer-qualification.yml) and [staff](../../.github/workflows/mfa-qualification.yml) results separately from provider evidence.
5. Review the [quality gates](../QUALITY_GATES.md) and the [access contract](ACCESS.md) before granting human approval for DJ-12. No release authorization is implied.

## Programme status

- **Approved (20)** — DJ-00 through DJ-11 and DJ-06A through DJ-06H.
- **Completed for human review (1)** — DJ-12. Approval pending.
- **Ready (0)** — Approval of DJ-12 would make DJ-13, DJ-14, DJ-16, DJ-17 and DJ-21 eligible. The next in tracker order is DJ-13.
- **Waiting for prerequisites (20)** — DJ-13 through DJ-21, DJ-22A through DJ-22F, DJ-22 and DJ-23 through DJ-26. None started.
