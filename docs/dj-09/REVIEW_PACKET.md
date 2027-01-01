# DJ-09 review packet · media asset ownership and storage

1 January 2027 UTC · **READY_FOR_REVIEW** · [Implementation tracker](../../IMPLEMENTATION_TRACKER.md) · [Storage contract and operational limits](STORAGE.md)

[Approved DJ-08 checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/fc01c0756adecb30ddfdab8fc4dbdfcc1d299e4a) · [Human approval and DJ-09 intake](https://github.com/Leydotpy/90-Nutmegs-db/commit/98426b9af9a3953317aa473b7a21c96365e1fcb7) · [Implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/8508dad13cc9f5db4dbc6a83168e04a51c4930f4) · [Source comparison](https://github.com/Leydotpy/90-Nutmegs-db/compare/fc01c0756adecb30ddfdab8fc4dbdfcc1d299e4a...8508dad13cc9f5db4dbc6a83168e04a51c4930f4)

## Review decision

Review the local storage boundary, the provisional admission limits, recovery and authorization behavior, and the outstanding requirements for provider activation. This concerns the Django product owner only. DJ-04, DJ-06 and DJ-07 were human-approved before intake. The reviewer approved DJ-08 after its published review. DJ-09 was the only eligible concern.

The [brief](../../agents/DJ-09_media_asset_ownership_and_storage.md), [architecture](../ARCHITECTURE.md), [ADR 0005](../adr/0005-media-and-jobs.md), [DJ-04 provider record](../../contracts/v1/PROVIDERS.md), [quality gates](../QUALITY_GATES.md) and [ecosystem amendment](../ecosystem-amendments/2026-12-06/README.md) define this boundary. [SF-13, SF-14 and SF-23](../TRACEABILITY.md) map to the following [historical sections](../SOURCE_SECTION_MAP.md) at [9c7c94e](https://github.com/Leydotpy/90-Nutmegs-db/blob/9c7c94e595c127f035e5a5a5043f5e22df627bf6/docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md). Part I covers §§10, 23 and §50 phase 9. Part II covers §§13, 59.1, 60, 64, 73–76 and the §84 media/upload gate. Only these ranges were retrieved for this concern. No legacy app or migration was imported. The protected historical and review branch heads remain unchanged.

## Files and canonical owners

| Paths | Review focus |
|---|---|
| `src/domains/media/__init__.py`, `models.py`, `migrations/__init__.py`, `0001_initial.py`, `0002_guards.py`, `0003_retention.py` | Nine new media tables, PostgreSQL integrity guards, evidence and reversible empty schema. |
| `src/domains/media/ports.py`, `intents.py`, `services.py`, `lifecycle.py`, `delivery.py` | The Django media owner reserves revisions, verifies independent evidence, reconciles, selects and retires. DJ-04 wire references are reused. |
| `src/domains/content/services.py`, `src/config/media.py`, `src/config/settings/base.py` | Reuse the catalogue owner lock, add a withdrawal-only path for archived items and bind the current staff proof and direct grant. Register the app. |
| `src/integrations/cloudflare.py`, `src/api/v1/media.py` | SDK boundary, authenticated raw Stream notification and transient upload response. No product HTTP route or OpenAPI change. |
| `src/pyproject.toml`, `src/uv.lock`, `src/scripts/check.sh` | Pinned Git SDK with both extras, optional storage dependency group included in development and an additional strict audit for registry dependencies. |
| `src/tests/test_media.py`, `src/tests/test_media_storage.py`, `src/tests/staff_access/checks.py`, `src/tests/test_identity.py`, `src/tests/test_isolation.py` | Domain, lifecycle, SDK and permission tests, exact table inventory and isolation checks. |
| `docs/dj-09/STORAGE.md`, `docs/dj-09/REVIEW_PACKET.md`, `IMPLEMENTATION_TRACKER.md` | Application interface, lifecycle, evidence, reviewer instructions and sole ledger. |

## Acceptance evidence

| Requirement | Evidence and expected result |
|---|---|
| Scoped and idempotent upload/finalise | [IngressTests](../../src/tests/test_media.py) covers duplicate keys and changed payloads, competing reservations and finalisation, active quota, malformed or oversized input, cross-show and organization ownership and authority revoked during inspection. One immutable verification wins. |
| Foreign, unverified or unsafe bytes | The same suite rejects foreign tenant/object substitutions, reused receipts and provider IDs, changed count or hash, ETag substitution, MIME mismatch, unsafe findings and public ingress. A parent withdrawal during the check quarantines the derivative. |
| Private origins, grant expiry and recovery | `LifecycleTests` checks the exact expiry instant, no-store header, mismatched ticket, timeout recovery without another allocation, lineage, hold and grace enforcement, parent deletion protection and idempotent confirmation. `MediaSchemaTests` exercises empty rollback/reapply and refusal to drop populated data. |
| SDK support and callback authentication | [StorageTests](../../src/tests/test_media_storage.py) exercises local R2 PUT signing, independent evidence despite a matching ETag, metadata and deletion calls, Images and Stream Direct Creator Upload, TUS headers and creator identity. Real SDK verification rejects forged, edited, expired, malformed and foreign callbacks. A duplicate cannot register bytes. |
| Public versus protected delivery | Two queries select eligible public show artwork. The tests reject unpublished targets, development hosts, old revisions after withdrawal and a withdrawal during edge resolution. Public copying requires separate approval. All protected actions and unqualified storage activation are denied. |
| Privilege and compatibility | [MediaAuthorityChecks](../../src/tests/staff_access/checks.py) requires independent live publication and media permissions, rechecks retries and rejects proof loss and revoked tenure. `StorageTests` submits the DJ-04 v1 storage projection to the existing validator and tests tenant and expiry rejection. DJ-04/05 wire schemas and event policies and the issuer policy are unchanged. |

## Commands and results

The Cloud executor was unavailable. Work used the GitHub connector with exact parent comparisons, fast-forward updates and file readback. No local worktree was accessible or changed. GitHub Actions used Ubuntu, Python 3.14.8, Django 5.2.20, uv 0.12.23 and isolated PostgreSQL 17.12. The application ran with separate Valkey 8.1.12 cache and broker services. Each final command below exited 0.

| CI evidence | Commands from `src/` | Result |
|---|---|---|
| [Greenfield Django](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53097565415) · `8508dad` | `./scripts/check.sh` | 192 application tests including 25 new media cases, 84% application coverage. Locked installs, pip check, Ruff formatting and lint, mypy, v1 registry and generated bindings, Git whitespace, Django checks, clean migrations and drift check, validated OpenAPI diff, three strict hashed registry audits and scoped secret scan. |
| Same run | `docker compose --profile jobs --env-file .env.example config --quiet`, `docker build` for web, worker and events, isolated transport imports and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci` | Configuration, image builds and dependency loss/recovery probes passed. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53056677084) · `2048abc` | `./scripts/check-issuer.sh` | 4 grant deadline and 13 protocol tests, isolated Django OAuth Toolkit 3.4.1 and advisory check. |
| [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53056677038) · `2048abc` | `./scripts/check-mfa.sh` with `controls`, `storage`, `bff`, `staff` and `lifecycle` separately | 11 + 10 + 15 + 20 + 5 = 61 tests, including the live local media permission case. |

**270 tests passed.** No skips reported by these suites. Repeated focused runs are excluded from that total. The path-filtered identity workflows ran on the indicated revision. Their identity code, platform media binding and privileged test did not change thereafter. The application run used the final source commit.

The [focused run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53097427336) completed `git -C .. diff --check fc01c0756adecb30ddfdab8fc4dbdfcc1d299e4a HEAD` and `uv run --locked --group jobs python manage.py test tests.test_media tests.test_media_storage --noinput` successfully with 25 tests. Its overall exit was 1 for two formatting differences. The final run includes those fixes. Earlier diagnostic runs also exposed import ordering and a nullable lookup typing issue. The temporary preview and diagnostic commands are removed. Only the storage audit was added to the standard validation script. The documentation update was checked for whitespace errors, conflict markers, missing relative targets, graph consistency and preservation of prior approvals.

## Security, data and rollback

The media migration graph depends only on `content.0003_season_namespace` and media itself. The schema is additive and has no historical import, live write or permission assignment. A genuine media verification record, its presentation and the transition to ready commit together. Failures preserve the intent for reconciliation or quarantine. Provider IDs stay in restricted metadata. No storage secrets, signed URLs or media bodies are stored in ordinary tables. Restrict access to audit and object metadata. Never export these tables to analytics without review.

On failure disable admission, delivery resolution and dispatch. Account for outstanding credentials through their maximum expiry, then reconcile ambiguous operations and outstanding deletion IDs. Restore the prior application with populated media tables preserved. Only on an isolated empty schema can `python manage.py migrate media zero` be used. A populated reverse migration refuses data loss. Fix forward and verify evidence, holds and object mappings. Live copy, backfill, routing reversal and restore need DJ-23 through DJ-26 evidence. [Retention and migration rules](STORAGE.md#retention-and-deletion)

## External boundary and outstanding decisions

- [GF-A2](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A2.md) separates the owner-bound request, stable object revision, application registration and any future worker authorization. Django owns the decision. No worker writes product tables. Stable wire fields, schemas, ownership and approved broker baseline are preserved. No supplementary ecosystem ADR was ratified. In particular EC-ADR-15 grants no Rust upload authority.
- The Git-pinned [pycflare 0.0.1](https://github.com/Leydotpy/pycflare/tree/f214c80de3843d47f0593386a60169c77e8bc801) code was real, including local signature generation and raw callback verification. Provider responses, credentials, independent evidence, public publication approval and replica controls were synthetic fixtures. No Cloudflare account, live byte transfer, multipart/resume, provider-enforced expiry, production origin, external callback delivery, HLS, range, replication or real deletion was tested.
- Provider activation is blocked pending independent enforcement and verification. The [capability record](STORAGE.md#cloudflare-capability-record) identifies byte limits, sealed generations, qualified SHA-256, quarantine, expiry, acknowledged deletion and external provider fields to verify. The Git dependency is outside the PyPI advisory index. The local checks do not qualify it for production. The reviewed amendment permits DJ-09 local completion on these terms.
- DJ-10 owns orchestration and processing intents using DJ-05. DJ-11 owns organization stewardship. DJ-12 owns the entitlement policy before protected issuance. DJ-21 and DJ-22B own live recording and video experiences. DJ-23 rehearses migration. DJ-24 verifies pinned actual providers, worker and BFF paths, including two-contributor broadcast, protected playback, recording and derivative recovery. DJ-25 owns abuse, capacity, key rotation, retention, observability and restore proof. DJ-26 retains the human release and rollback gates.

## Reviewer verification

1. Review the source comparison and [storage contract](STORAGE.md). Confirm the storage profile remains unavailable to production and the normal Django images cannot load a test adapter.
2. On a disposable PostgreSQL 17.12 database with separate Valkey cache and broker services, use the environment names and uv version in the [application workflow](../../.github/workflows/django-greenfield.yml). From `src/` with the approved commit in local Git history run the following.

```sh
export DJANGO_SETTINGS_MODULE=config.settings.test
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_media tests.test_media_storage --verbosity 2
CONTRACT_BASE_REV=fc01c0756adecb30ddfdab8fc4dbdfcc1d299e4a ./scripts/check.sh
```

3. Verify the concurrent finalisation produces one registration. Check that a matching ETag without evidence cannot register, a forged signature leaves no receipt, an expired or foreign grant cannot be returned and a failed removal stays pending.
4. Use the isolated [staff workflow](../../.github/workflows/mfa-qualification.yml) to run `./scripts/check-mfa.sh staff`. Verify the same key fails on loss of either permission or the live proof. Review the unchanged DJ-04 and DJ-05 artifacts and confirm the tracker changed only the DJ-08 and DJ-09 rows.
5. Review the five-minute ceiling, quota defaults, 24-hour cleanup grace, provider evidence gaps and platform-only scope. Approval of DJ-09 does not authorize production credentials, signing or cutover.

## Programme status

- **Approved (17)** — DJ-00 through DJ-08 plus DJ-06A through DJ-06H.
- **Completed for review (1)** — DJ-09. Human approval remains pending.
- **Ready (0)** — no further task is eligible before approval.
- **Pending (23)** — DJ-10 through DJ-21, DJ-22A through DJ-22F, DJ-22 and DJ-23 through DJ-26. Approval would make DJ-10 and DJ-11 eligible. Neither has started.
