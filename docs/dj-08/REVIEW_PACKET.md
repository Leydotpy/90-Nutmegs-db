# DJ-08 review packet · football taxonomy and sports metadata

31 December 2026 UTC · **READY_FOR_REVIEW** · [Tracker](../../IMPLEMENTATION_TRACKER.md) · [Contract, filters and migration map](FOOTBALL.md)

[Approved input 594efdc](https://github.com/Leydotpy/90-Nutmegs-db/commit/594efdc0ca9179450e2d865b655d0222e9b71281) · [DJ-07 approval and DJ-08 intake](https://github.com/Leydotpy/90-Nutmegs-db/commit/511020f660cb24a29767cf6c32df7c75c8b2dc00) · [Implementation 3c3f822](https://github.com/Leydotpy/90-Nutmegs-db/commit/3c3f822fc3aa1c71347a173001744e255ba3a326) · [Compare to input](https://github.com/Leydotpy/90-Nutmegs-db/compare/594efdc0ca9179450e2d865b655d0222e9b71281...3c3f822fc3aa1c71347a173001744e255ba3a326)

## Decision requested

Review the football domain, its internal application interfaces, domestic versus regional scope, source ordering and independent editorial permissions. Only DJ-07 was a prerequisite. The human approval of the published DJ-07 review made both DJ-08 and DJ-09 eligible. The lower numbered concern ran first. No media or other dependent work started.

The [brief](../../agents/DJ-08_football_taxonomy_and_sports_metadata.md), [domain model](../dj-01/DOMAIN_MODEL.md), [tenant policy](../adr/0002-identity-and-tenancy.md), [API conventions](../adr/0003-http-and-compatibility.md), [lifecycle policy](../adr/0004-data-lifecycle.md) and [ecosystem amendment](../ecosystem-amendments/2026-12-06/README.md) govern this change. [SF-06 and SF-35 trace](../TRACEABILITY.md) and [source map](../SOURCE_SECTION_MAP.md) led to only these historical passages at [9c7c94e](https://github.com/Leydotpy/90-Nutmegs-db/blob/9c7c94e595c127f035e5a5a5043f5e22df627bf6/docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md) — Part I §§8–9, 37 and §50 phase 4, Part II §§4, 15–16, 26 and phase 7. The historical checkpoint and amendment review branch remained at their pinned commits. No old application or SF programme changes.

## Files and ownership

| Paths | Review focus |
|---|---|
| `src/domains/football/` | Package, `models.py`, `facts.py`, `imports.py`, `editorial.py`, `selectors.py`. Django owns public UUIDs, typed provider facts and links, optimistic editorial changes, aliases, transfers, corrections and bounded reads. |
| `src/domains/football/migrations/` | Package, `0001_initial`, `0002_integrity`, `0003_geography`. PostgreSQL owns FK, uniqueness, type, interval, fixture, history and rollback guards. |
| `src/config/settings/base.py`, `src/config/football.py` | Register the app and resolve live staff authority. No change to the identity implementation or granted rights. |
| `src/domains/content/services.py`, `src/domains/content/selectors.py` | Content validates the locked catalogue endpoint and can narrow an authorized feed with a server-owned selection. The existing call and cursor format are preserved for unfiltered clients. |
| `src/api/v1/football.py` | Read-only DRF cards. No new route, issuer, entitlement, callback or OpenAPI change. |
| `src/tests/test_football.py`, `src/tests/staff_access/checks.py` | Synthetic domain, PostgreSQL and v1 contract cases plus a real local privileged session exercising the staff binding. |
| `src/tests/test_identity.py`, `src/tests/test_isolation.py`, `src/tests/test_catalogue.py` | Account for the 15 new tables and exact dependency graph. Restore all migration leaves after the catalogue reversal test, including the dependent football app. |
| `docs/dj-08/{FOOTBALL,REVIEW_PACKET}.md`, `IMPLEMENTATION_TRACKER.md` | Contract and crosswalk, evidence and the sole programme ledger. |

## Acceptance evidence

| Required behavior | Reproduction in [test_football.py](../../src/tests/test_football.py) unless indicated |
|---|---|
| Stable provider and public identity | `ImportTests` keeps "0", separates namespaces and kinds, preserves UUIDs and aliases through renames and rejects stale or conflicting input. `DeliveryTests` concurrently sends two first deliveries and two corrections against one version. Expect one first observation and one winning edit. |
| Provenance and correction history for GF-A2 | Replay `score-9` on the same fixture, reject a conflicting same revision, then correct minute 8 to 9 under revision 2. Expect one incident, two observations with source times and two repair intents. A move to a foreign fixture fails. `BrowseTests` covers withdrawal, reinstatement and an editor overriding subsequent input. |
| Transfer and editorial decisions | `EditorialTests` exercises half-open role periods, club changes, simultaneous national membership, stable person ID, invalid overlap, backdating, stale edits, protected fields, explicit return to provider control and immutable evidence. |
| Fixture integrity and time | `ImportTests` rejects identical sides, incomplete live pairings, naive times, a team outside the fixture, inverse participant edits and reopening a finished match. Offset kickoff input is converted to UTC. `BrowseTests` distinguishes the domestic league, regional competition and sport season. |
| Browse and filtering | `BrowseTests` exercises all kinds, exact alias ambiguity, contextual resolution, membership at the transfer boundary, fixture filtering, signed pagination, scope and expiry. One query each for the tested public detail, collections and roster. `LinkTests` checks one-query catalogue serialization and prevents widening a cursor. |
| Authorization and privacy | `LinkTests` rejects mixed editors, foreign or archived shows, wrong-parent episodes and empty or dual endpoints. Draft, premium and retracted links stay hidden. [FootballAuthorityChecks](../../src/tests/staff_access/checks.py) exercises live proof, permission loss, independent publication authority and revocation. |
| Provider failure isolation | `DeliveryTests` uses a test-only typed adapter. A timeout preserves committed facts. A retry advances the same identity. Fetching from inside a write transaction fails. No provider SDK or fake is wired into production. |
| Migration rehearsal | `FootballSchemaTests` removes and recreates the empty app, then confirms a populated reversal fails with the data and migration state intact. The suite includes the catalogue and identity regression checks. |

## Commands and evidence

The Cloud executor failed at startup. Work used the GitHub connector with exact parent comparisons, forward-only branch updates and readback. No local worktree was accessible or modified. Tests ran on GitHub Actions Ubuntu runners with locked Python 3.14.8, Django 5.2.20 and uv 0.12.23, disposable PostgreSQL 17.12 and separate Valkey 8.1.12 services for the application. Each successful command below exited 0. Test counts are by suite. Repeated targeted runs are excluded.

| Run and revision | Command from `src/` | Result |
|---|---|---|
| [Application and runtime](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53053554770) · `3c3f822` | `./scripts/check.sh` | 167 application tests including 23 football tests, 82% application coverage. Locked sync and pip checks, Ruff format/lint, v1 descriptor and registry checks, Git diff whitespace, mypy, system and migration checks, full tests, validated OpenAPI diff, both strict hashed pip audits and scoped secrets scan. |
| Same run | `docker compose --profile jobs --env-file .env.example config --quiet`, web, worker and events `docker build` profiles, isolated Broka import checks and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci` | All three images built. Readiness returned 503 before migration and during dependency loss, and 200 after recovery. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53052577686) · `2d93711` | `./scripts/check-issuer.sh` | 4 grant deadline and 13 protocol tests, isolated Django OAuth Toolkit 3.4.1 and dependency audit. |
| [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53053172876) · `dc333e3` | `./scripts/check-mfa.sh` separately with `controls`, `storage`, `bff`, `staff` and `lifecycle` | 11 + 10 + 15 + 19 + 5 = 60 tests, including the dual-grant link and proof revocation check. |

**244 passing tests**, with no reported skips in those suites. The path-filtered issuer and staff workflows ran at the listed revisions. The issuer binding and qualified identity code did not change subsequently. The staff fixture and curation permission adapter are unchanged since the staff run. The application suite ran on the final source commit. Its coverage figure excludes the separately executed issuer and staff environment.

The [focused diagnostic run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53053374638) executed `git -C .. diff --check 594efdc0ca9179450e2d865b655d0222e9b71281 HEAD` and `uv run --locked --group jobs python manage.py test tests.test_football --noinput` successfully. Its overall exit was 1 because Ruff requested a line wrap. Earlier development runs exposed a PostgreSQL index/table name collision, type errors and an invalid test setup for show archiving. Those were corrected. Temporary diagnostic output and focused test invocations were removed. The final [standard script](../../src/scripts/check.sh) matches the approved input byte for byte. Its normal Git check also passed against the Actions push base. The documentation-only update was checked independently for new whitespace errors, conflict markers, relative links and the dependency graph.

## Compatibility, safety and recovery

The first migration depends only on `content.0003_season_namespace`. The second adds PostgreSQL guards for identity and subtype, immutable evidence, participants and non-overlapping transfers. The third preserves country-level leagues and permits current club membership. These are additive app tables with no backfill, permission assignment or production write. Existing content and auth migrations and approved evidence are untouched.

If a rollout fails, stop ingest and editorial writes, remove the consumer binding and revert application readers to the previous compatible build with tables intact. Only on an isolated empty database, `python manage.py migrate football zero` can remove the schema. Never reverse through populated data. Preserve evidence, reconcile revisions and projection repair IDs, then fix forward. Any restore or production switch requires the DJ-23/25/26 rehearsal and authorization.

Successful editorial effects, audit evidence and local repair intent commit together. Access denial is logged with a bounded event. No external service receives database access. Limit source and audit reads, keep personal or medical data and raw feed bodies out of observations, and settle provider licensing, expiry, erasure and purge authority before live data. Public IDs carry no playback or tenant privileges. Operations must quarantine ambiguous external identities and conflicting history. There is no automatic cross-feed merge.

## Boundaries and remaining gates

- [GF-A2](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A2.md) applies to Django-owned event provenance. The provider reference, source time, stable event ID and correction history remain local. DJ-04/05 schemas and registry are unchanged. A downstream wire format needs owner and human review with compatibility and reversal evidence. EC-ADR-10 through EC-ADR-19 remain proposals.
- PostgreSQL, Valkey, Django, the isolated toolkit issuer and the local Chromium/MFA harness are real test components. Sports data is synthetic. No sports provider, signed sports callback, production client, upload, broadcast clock, media worker, Rust integration, live network delivery or end-user cutover was exercised. There is no such DJ-08 endpoint or production fake. No production readiness claim.
- DJ-09 owns asset intent, upload expiry, checksums and registration. DJ-11 owns organization rights, DJ-12 commercial authorization, DJ-15 follows, DJ-16 chapters, DJ-18 discovery, DJ-21 and DJ-22F matchday use, DJ-22C mentions, disambiguation and semantic enrichment. No external infrastructure gates these local tests.
- DJ-23 owns historical reconciliation. DJ-24 must test actual providers and workers against pinned builds, including authentic delivery, failure and replay, qualified BFFs, two-contributor broadcast, playback, recording and derivative recovery. DJ-25 owns operations, load, abuse and restore evidence. DJ-26 retains capability-specific human release and rollback gates.

## Reviewer verification

1. Review the [comparison](https://github.com/Leydotpy/90-Nutmegs-db/compare/594efdc0ca9179450e2d865b655d0222e9b71281...3c3f822fc3aa1c71347a173001744e255ba3a326) and follow the application, issuer and staff runs above. Check that `src/scripts/check.sh` matches the input, identity source and approved contracts have no diff, and no migration belongs to a previous app.
2. Use a disposable PostgreSQL 17.12 database and separate Valkey cache and broker instances with the [CI variables](../../.github/workflows/django-greenfield.yml). In `src/` install the pinned uv version, set `DJANGO_SETTINGS_MODULE=config.settings.test` and run the following with the approved input available in Git.

```sh
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_football --verbosity 2
CONTRACT_BASE_REV=594efdc0ca9179450e2d865b655d0222e9b71281 ./scripts/check.sh
```

3. Inspect the replay and transfer cases. Verify two retained revisions for one event ID, one current club at the transfer boundary and no disclosure of a withdrawn or paid result. Verify the stale version and alias collision cases fail without overwriting a decision.
4. In the separate [staff qualification environment](../../.github/workflows/mfa-qualification.yml), run `./scripts/check-mfa.sh staff`. Confirm a valid staff session alone cannot curate, a stale proof cannot write and granting curation alone cannot link a show. Revocation must invalidate the command.
5. In the [tracker](../../IMPLEMENTATION_TRACKER.md) confirm DJ-07 approval, DJ-08 review state and DJ-09 readiness. Only the reviewer can approve DJ-08.

## Programme snapshot

- **Approved (16)** — DJ-00 through DJ-07, plus DJ-06A through DJ-06H.
- **Completed for review (1)** — DJ-08.
- **Ready (1)** — DJ-09, media asset ownership and storage. It has not started.
- **Pending (23)** — DJ-10 through DJ-21, DJ-22A through DJ-22F, DJ-22 and DJ-23 through DJ-26.

**Human approval of DJ-08** remains pending.
