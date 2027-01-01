# DJ-11 review packet · creator accounts, networks and publishing

## Decision and scope

**READY_FOR_REVIEW · 1 January 2027 · Human approval pending.** The reviewer approved **DJ-10** at the [previous checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/623eeb00ce55fb14841a44e133b2c2b5a37b24cd). The [tracking commit](https://github.com/Leydotpy/90-Nutmegs-db/commit/8108189442a660852969406a2371a44c694fbe7a) recorded that decision and began DJ-11, the sole eligible concern. DJ-06, DJ-07, DJ-08 and DJ-09 already had human approval. The [tracker](../../IMPLEMENTATION_TRACKER.md) remains the execution record.

- Branch `rewrite/django-greenfield`. Base `623eeb00ce55fb14841a44e133b2c2b5a37b24cd`. [Final code and tests](https://github.com/Leydotpy/90-Nutmegs-db/commit/8e42ae4db97a47e024c8abf918e735f3c80b509e) at `8e42ae4db97a47e024c8abf918e735f3c80b509e`. [Compare source changes](https://github.com/Leydotpy/90-Nutmegs-db/compare/623eeb00ce55fb14841a44e133b2c2b5a37b24cd...8e42ae4db97a47e024c8abf918e735f3c80b509e). The follow-up commit contains only this packet, the [Studio application contract](STUDIO.md) and the tracker.
- [DJ-11 brief](../../agents/DJ-11_creator_accounts_networks_and_publishing.md), [domain model](../dj-01/DOMAIN_MODEL.md), [ADR 0002](../adr/0002-identity-and-tenancy.md), [ADR 0004](../adr/0004-data-lifecycle.md) and [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) govern this change. The [trace](../TRACEABILITY.md) and [source map](../SOURCE_SECTION_MAP.md) direct SF-39 to Part II §§21–23, §41 and Phase 11 at `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. DJ-11 covers team authority, networks, safe transfer and editorial workflow. Commercial packages and reports remain with their product owners.
- The cloud executor was unavailable. All repository work used the GitHub connector with parent checks, fast-forward updates and file readback. Checks ran in GitHub Actions on isolated services. No local worktree was available for inspection or changed. The approved SF checkpoint and amendment review branch matched their pinned revisions. No legacy app, migration or runtime was imported. No live data or deployment changed.

## Changes and ownership

All paths below are under `src/`. No prior migration, external contract, generated schema, lockfile, identity implementation or CI workflow changed in the final comparison. The standard validation script is restored byte for byte.

| Files | Responsibility |
|---|---|
| `domains/creators/__init__.py`, `models.py`, `migrations/__init__.py`, `0001_initial.py`, `0002_guards.py` | Creator profile, organization, membership, invitation, stewardship, transfer, network and links, editorial review and creator audit. PostgreSQL constraints and triggers protect identity, scope and history. |
| `domains/creators/authority.py`, `teams.py`, `networks.py`, `editorial.py`, `selectors.py` | Live permission matrix, scoped commands, consent, retry handling, asset and rights review, scheduled authority and bounded reads. |
| [api/v1/creators.py](../../src/api/v1/creators.py) | Studio v1 functions, strict request bodies where applicable, explicit target and authority versions. No new public route. |
| `domains/content/commands.py`, `models.py`, `services.py`, `selectors.py`, `migrations/0004_organization_publication.py` | Scoped organization editor, catalogue transitions and public selection. Extend the DJ-07 draft-only organization rule to allow approved publication. Unassigned shows stay draft-only. |
| `domains/media/intents.py`, `lifecycle.py` | Keep each organization's show media in the stable show partition. Recheck current stewardship when issuing or withdrawing. |
| `config/settings/base.py`, `publish_catalogue.py`, `telemetry.py` | Register creators, route scheduled work by ownership and allow the redacted denial event. |
| [tests/test_creators.py](../../src/tests/test_creators.py), `tests/test_identity.py`, `tests/test_isolation.py` | 33 new tests, expected table inventory, migration ancestry and package isolation. |

## Acceptance evidence

The following are PostgreSQL transaction and v1 contract tests in `tests.test_creators`. The other suites exercise the existing platform, identity, catalogue, sports, media and processing behavior.

| Requirement | Evidence and expected result |
|---|---|
| Accounts and invitations | `TeamTests` checks onboarding, retries, changed input, exact expiry, revocation, wrong recipient or organization, loss of inviter authority and replay. Two concurrent acceptances create one membership. No staff permissions are issued. |
| Permissions and tenant isolation | `TeamTests` and `AccessBoundaryTests` cover role limits, attempted escalation, wrong issuer, client, subject, grant, scope or resource, absent grants, stale factors, restricted pending offers and access revoked during storage I/O. `GuardTests` denies a producer editorial powers and rejects foreign assets. |
| Networks and ownership | `TransferTests`, `GuardTests` and `AccessBoundaryTests` cover distinct parties, expiry, rescission, in-flight uploads, same-tenant network links, old approvals, stale media authority, competing acceptances and one transfer record. An injected audit failure rolls back the entire transfer. Direct reassignment, deletion and audit edits fail. |
| Publication | `PublishingTests` and `GuardTests` exercise show, season and episode visibility, rejection, revocation and denial of self-approval, absent rights, incomplete metadata, mismatched media, commercial restrictions, unpublished parents, cancellation, scheduled revalidation and competing release. Replaying a successful tick does not emit another intent. |
| Contract, bounds and migrations | `AccessBoundaryTests` separates content tags from stewardship and checks membership versions. `TeamTests` rejects unknown input. `TransferTests` pages four shows without duplication and limits the first owner page to six queries including transaction overhead. `SchemaTests` reverses empty tables, reapplies the graph and refuses a populated reversal. |

## Validation and results

GitHub Actions used Ubuntu 26.04, CPython 3.14.8, Django 5.2.20, uv 0.12.23, PostgreSQL 17.12 and separate Valkey 8.1.12 cache and broker services. **336 tests passed** across the application, issuer and staff workflows. No suite reported a skipped test. The total includes the 33 creator tests once, within the final application suite. The commands below ran from `src/`. See the linked scripts and logs for individual flags and versions.

| Run and revision | Command | Result |
|---|---|---|
| [Focused](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130341909) · `40edb54` | `git -C .. diff --check 623eeb00ce55fb14841a44e133b2c2b5a37b24cd HEAD` and `uv run --locked --group jobs python manage.py test tests.test_creators --noinput` | Both exited 0. All 33 tests passed. The diagnostic job exited 1 for two outstanding Ruff formatting differences. |
| [Final application](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130573560) · `8e42ae4` | [`./scripts/check.sh`](../../src/scripts/check.sh) with the CI comparison base | Exit 0. 258 tests, 87% total statement coverage and 95% for the Studio v1 module. Locked sync, pip check, Ruff format and lint, mypy, v1 compatibility, Git whitespace, Django checks, fresh migrations, migration drift, generated OpenAPI validation and comparison, three strict hashed dependency audits and scoped secret scan passed. |
| Same final run | `docker compose --profile jobs --env-file .env.example config --quiet`, the three [workflow builds](../../.github/workflows/django-greenfield.yml), event transport import checks and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci` | Exit 0. Web, worker and events images built. Runtime smoke checks include pre-migration readiness and cache and database loss and recovery. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130093654) · `394e6e6` | `./scripts/check-issuer.sh` | Exit 0. 4 grant deadline and 13 issuer protocol tests passed. |
| [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130093676) · `394e6e6` | `./scripts/check-mfa.sh` for `controls`, `storage`, `bff`, `staff` and `lifecycle` | Exit 0. 11 + 10 + 15 + 20 + 5 = 61 tests passed. Both identity workflows ran at the last configuration change. Subsequent code changes affected the Studio interface, media intents, tests and the temporary check script only. |

### Findings resolved during validation

The [migration preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53112512616) generated the new schema with `call_command("makemigrations", "creators", dry_run=True, verbosity=3)`. Ruff then flagged formatting and the job exited 1. The [initial registration](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53112648917) exposed two missing-table errors after an identity migration rehearsal and a graph isolation failure. The new migration kept its swappable user dependency and dropped the redundant dependency on the latest identity migration, which pulled in events. That job exited 1. The identity and isolation regressions pass with the corrected graph.

[Early format](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53128925784), [type and lint](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53129298684) and [format](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53129485545) jobs exited 1. Explicit asset and episode branches resolved the nullable UUID lookups. The [first 14 tests](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53129727882) exposed malformed DRF validation details when rejecting unknown fields. The boundary now returns a structured validation error. [28 focused tests](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53129905754) passed before a formatting failure. The [next run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130093678) passed 31 focused and 256 total tests plus image checks. The last focused run added two contract and race tests. The final source restored the normal script and applied the two Ruff changes. The failed intermediate jobs are excluded from qualification totals.

## Security, data and operations

- Organization membership authorizes a requested tenant only after the active account and Studio grant pass. The show lock serializes child changes. Peer organizations and accounts lock in UUID order. The scheduler rechecks a prior single-revision decision against live authority. A policy hold leaves the schedule intact for cancellation. Review held counts before retrying. Avoid automatic retries on permission errors or stale versions.
- The [Studio contract](STUDIO.md) records the choices to review. These include the 48-hour in-app invitation, one protected owner, restricted delegation, two independent owners for a transfer, fresh factor requirements and independent editorial approval. A rights UUID is the publisher's attestation reference. Operational verification of the referenced rights record is essential before real publication.
- Creator display name, biography, team associations and unpublished material are restricted data. Successful changes record UUIDs, action, version, time and correlation in append-only `CreatorAudit` rows in the mutation transaction. Transfers retain both tenant IDs. Keyed commands store a retry UUID and digest. Catalogue audit retains the publication mandate and ticket. Denials use redacted telemetry. Keep audit reads restricted and apply ADR 0004 retention and hold controls. A disabled account loses access. Do not delete protected ownership evidence to complete an erasure. Reconcile ownership succession, profile anonymization and audit retention with the identity and privacy owners before release.
- Organization assets keep their show UUID as storage partition through a transfer. The new steward controls the show, including its existing media. Transfer does not rewrite provider evidence, grant entitlements or retroactively withdraw public releases. The source organization loses Studio access. No credentials or object keys are exposed by Studio. Producers and successful recordings have no editorial mandate.
- The existing content intent remains local. DJ-04/05 have no approved Studio event or notification route. Membership checks read live state. A future external consumer requires a reviewed schema and delivery path. No additional queue, playback policy, media runtime or Rust dependency was added. EC-ADR-10 through EC-ADR-19 remain proposals.

## Migrations and rollback

`creators.0001_initial` follows the swappable user, `content.0003_season_namespace` and `media.0003_retention`. `creators.0002_guards` adds authority and history triggers. `content.0004_organization_publication` follows the guards, changes the ownership constraint and checks organization approval on release transitions. Original DJ-07 ancestry remains independently testable. There is no historical backfill, reassignment or modification to approved migrations. Rehearse constraint and trigger locks on representative data before deployment.

For a failed rollout, stop Studio access and the scheduler, isolate affected public projections, snapshot the database and reconcile pending uploads, transfers, reviews, schedules and publication intents. Preserve existing releases, audit rows and ownership. Keep the additive schema in place if populated. Restore the previous application with organization workflows disabled or roll forward with a correction. Recheck visibility before resuming traffic. For an empty disposable schema only, inspect `python manage.py migrate creators zero --plan`, reverse the dependent content migration and creator migrations, then reapply all leaves. The regression test demonstrates that a populated reversal is refused. A destructive rollback or production restore was not run.

## Integration limits and handoff

Real local execution covered Django, PostgreSQL, the established isolated identity profiles and the catalogue scheduler. `CreatorFixture` supplies synthetic access and factor state against real local users. `TestStorage` supplies provider results through the existing media contract. No public Studio endpoint, live token scope, production signing, third-party notification, licence verification, BFF integration, remote processor or storage service was qualified. Studio activation stays closed. These limitations do not block the [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) application tests.

- DJ-12 owns entitlement and commercial package policy. DJ-13 owns payment integration. DJ-19 and DJ-22E own reporting. DJ-21 must route eligible recording results through draft and review. DJ-23 owns source crosswalks and reconciliation.
- DJ-24 must demonstrate real issuer-backed Studio access, resource and factor binding, revocation, BFF behavior, actual media providers and the applicable integrated recording and playback gates. DJ-25 owns measured load, abuse controls, retention, recovery and restore. DJ-26 retains cutover and rollback approval. See [quality gates](../QUALITY_GATES.md). No scoped blocker remains for human review.

## Reviewer verification

1. Compare the source result with `623eeb0` and review the two affected tracker rows. Check the protected owner and membership guards, the trigger dependencies, the distinct stewardship tag and the separation of platform and organization resolvers.
2. Use a clean checkout with Git history and disposable PostgreSQL and Valkey services. Reproduce the [workflow environment](../../.github/workflows/django-greenfield.yml), including the cache, broker and database variables. Run from `src/`.

```sh
export DJANGO_SETTINGS_MODULE=config.settings.test
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_creators --verbosity 2 --noinput
CONTRACT_BASE_REV=623eeb00ce55fb14841a44e133b2c2b5a37b24cd ./scripts/check.sh
```

3. Inspect the concurrency tests for one successful acceptance or release, one current stewardship and one transfer audit with both organizations. Confirm rollback on an audit error. Check that a source network cannot follow the show and an old approval fails after transfer.
4. Inspect the schedule tests for held releases after a membership change or withdrawn media. Check that missing rights, a producer, a revision author and an unrelated tenant cannot authorize publication. Confirm successful release writes one intent.
5. Inspect the [issuer](../../.github/workflows/issuer-qualification.yml) and [MFA](../../.github/workflows/mfa-qualification.yml) run links above, the disabled public surface and real qualification requirements. Decide on DJ-11 separately from deployment.

## Programme status

- **Approved (19)** — DJ-00 through DJ-10 and DJ-06A through DJ-06H.
- **Completed for human review (1)** — DJ-11. Human approval is pending.
- **Ready (0)** — DJ-12 alone becomes eligible on approval of DJ-11.
- **Waiting for prerequisites (21)** — DJ-12 through DJ-21, DJ-22A through DJ-22F, DJ-22 and DJ-23 through DJ-26. None started.
