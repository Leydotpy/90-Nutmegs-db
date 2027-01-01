# DJ-14 review packet · Playback progress and listening sessions

**READY_FOR_REVIEW · 1 January 2027.** Human approval is pending. The [tracker](../../IMPLEMENTATION_TRACKER.md) records DJ-06, DJ-07 and DJ-12 as approved. The [start commit](https://github.com/Leydotpy/90-Nutmegs-db/commit/750f77d5f16163181ab58d7324975c76824ca3fc) began DJ-14 from [`096b25e5076f6eea970cd296396a4ed549f609c1`](https://github.com/Leydotpy/90-Nutmegs-db/commit/096b25e5076f6eea970cd296396a4ed549f609c1) on `rewrite/django-greenfield`. DJ-13 is independent of these prerequisites.

## Scope and evidence

- The [tested source](https://github.com/Leydotpy/90-Nutmegs-db/commit/d378621375d232d11bdf16bf5525116382236e21) is `d378621375d232d11bdf16bf5525116382236e21`. [Compare the changes](https://github.com/Leydotpy/90-Nutmegs-db/compare/096b25e5076f6eea970cd296396a4ed549f609c1...d378621375d232d11bdf16bf5525116382236e21). The final documentation commit adds the runbook, this packet and the tracker result.
- The cloud executor failed to start. No local worktree could be inspected or changed. The GitHub connector provided immutable file reads, expected-parent checks, non-forced updates and byte-for-byte readback. GitHub Actions ran from clean checkouts against disposable services. The SF and overlay reference branches matched their pinned commits. No changes to the legacy implementation, production data, identity stack, runtime routes or approved DJ-04/05 contracts.
- The [brief](../../agents/DJ-14_playback_progress_and_listening_sessions.md), [domain map](../dj-01/DOMAIN_MODEL.md), [ADR 0002](../adr/0002-identity-and-tenancy.md), [ADR 0003](../adr/0003-http-and-compatibility.md), [ADR 0004](../adr/0004-data-lifecycle.md) and [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) govern the design. [Traceability](../TRACEABILITY.md) and the [source map](../SOURCE_SECTION_MAP.md) restrict the historical review at `9c7c94e595c127f035e5a5a5043f5e22df627bf6` to SF-10, SF-29, SF-31 and SF-43. These map to Part I §12 and §50 phase 7 and Part II §§6, 9, 32–33 and phases 1, 3 and 15.
- During the task the reviewer separately approved [ADR 0010](https://github.com/Leydotpy/90-Nutmegs-db/commit/c0e04d0c3825ec7629a1f0a771fd9df9793581d9) and the real Flutterwave sandbox exercise. The [isolated workflow](../../.github/workflows/flutterwave-sandbox.yml) and [operator instructions](../dj-13/BILLING.md#real-sandbox-handoff) belong to that authorization. [Run 53202345174](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202345174) passed four pinned SDK fixture tests. The six-input check exited 1 before network access to Flutterwave. DJ-13 remains blocked on actual provider evidence. No production payment capability was enabled.

## Changed files and responsibilities

| Area | Responsibility |
|---|---|
| [Playback package](../../src/domains/playback/) and its migrations | `models.py` stores owner, device, one position per timeline, session and preferences. `authority.py` verifies the trusted principal and resolves the current DJ-12 policy. `sessions.py` handles transfer, device revocation and versioned events. `history.py` owns continuation, guest consumption and expiry cleanup. `preferences.py` resolves user and show defaults. |
| [Listener contract](../../src/api/v1/playback.py) and [OpenAPI profile](../../contracts/playback/v1/openapi.yaml) | Six isolated paths with strict input, private projections, ETags, idempotency, status codes and no-store responses. The main API remains unchanged. |
| [App registration](../../src/config/settings/base.py), [identity](../../src/tests/test_identity.py) and [isolation](../../src/tests/test_isolation.py) | Register the app and assert its tables, owned module paths and migration ancestry. The validation script is restored to its original contents. |
| [Domain tests](../../src/tests/test_playback.py), [API tests](../../src/tests/test_playback_api.py) and [playback runbook](PLAYBACK.md) | Behavioral, concurrency, lifecycle and schema evidence. This packet and the implementation tracker record review status and next actions. |

## Acceptance matrix

| Requirement | Verified behavior |
|---|---|
| One progress source, bounds and completion | PostgreSQL uniqueness includes the null on-demand programme. The session references that position. Reject negative, fractional, boolean and excessive values. A seek near the end does not complete an item. Explicit completion at 1,188 of 1,250 ms succeeds and 1,187 fails. Duplicate completion has one effect. |
| Conflicts and concurrency | Two first devices yield one active lease. Concurrent checkpoints have one accepted position. Transfer requires the current validator. Previous devices, stale sequence numbers, old same-time retries and passive rewinds cannot overwrite or project newer history. An explicit backward seek survives. |
| Session lifecycle and authority | Pause, resume, close, expiry, restart, entitlement loss, wrong client and audience, mismatched episode, cross-account requests and revocation are tested. Resume and transfer re-evaluate access. Device inventory excludes installation bindings and revoked entries. |
| Guest merge | Public-only guest playback uses an expiring, server-issued proof. Simultaneous consumption moves each eligible record once. Deliberate account progress wins. Expired, reused or wrong-owner bindings cannot take over the destination. No queue is created. |
| Continuation, preferences and query budgets | Signed owner-bound cursor, tamper checks, invalidation, completion exclusion, access filtering, global and show preferences and explicit rate override. One eligible public candidate uses at most 20 queries and a representative update at most 25 including authorization. Each page checks at most ten candidates. |
| Programme timing | Local fixtures cover seek, reconnect, stale or missing mapping, changed revision, discontinuity, mismatched resource authority and independent on-demand resume. DJ-12 must allow programme access and validate eligibility. |
| API and compatibility | Actual DRF requests exercise preconditions, retry, throttle, invalid payloads, ownership denial, handoff, continuation and revocation. The generated private profile validates, matches the committed schema and stays unmounted in the normal application. A legacy seconds-only checkpoint converts once and preserves completion semantics. |

## Validation

GitHub Actions used Ubuntu 26.04, CPython 3.14.8, Django 5.2.20, uv 0.12.23, PostgreSQL 17.12 and Valkey 8.1.12. **429 tests passed** across the application, issuer, MFA, BFF and staff profiles. This includes the 27 DJ-14 tests once. No test skips were reported in the final suites. The separate DJ-13 sandbox attempt and repeated diagnostic runs are excluded. Commands below ran under `src/`.

| Command and revision | Result |
|---|---|
| [Focused run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53203086956), `3d350a8` | `git -C .. diff --check 096b25e5076f6eea970cd296396a4ed549f609c1 HEAD`, validated isolated OpenAPI generation and exact file comparison, followed by `uv run --locked --group jobs python manage.py test tests.test_playback tests.test_playback_api --noinput --durations 4`. These commands exited 0. All 27 tests passed in 15.744 s. The separate formatting status is recorded below. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53178193946), `d84b17b` | `./scripts/check-issuer.sh` passed four deadline and thirteen issuer protocol tests. |
| [MFA, BFF and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53178193969), `d84b17b` | `./scripts/check-mfa.sh` with `controls`, `storage`, `bff`, `staff` and `lifecycle` passed 11, 10, 15, 20 and 5 tests. These path-filtered workflows ran at the last configuration change. Both identity workflows exited 0. |
| [Schema checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53178194001), `d84b17b` | Clean PostgreSQL migrations, the 324 preceding application tests and image checks passed with the new tables. |
| [Final application run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53203282767), `d378621` | The original [`./scripts/check.sh`](../../src/scripts/check.sh) exited 0. All 351 tests passed in 233.268 s. Overall statement coverage reached 89% and the playback API reached 97%. Locked installs, pip check, formatting, lint, mypy on 138 files, v1 compatibility and bindings, `git diff --check`, migration drift and clean apply, OpenAPI comparison, three package audits and scoped secret scan passed. The [workflow](../../.github/workflows/django-greenfield.yml) also passed `docker compose --profile jobs --env-file .env.example config --quiet`, web, worker and event image builds, transport imports and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci`. Readiness recovered after service loss. |

The focused contention test sent 32 updates in eight rounds of four concurrent deliveries against one lease with simulated heartbeat intervals. PostgreSQL applied exactly eight changes. That test took 1.339 s on the focused runner including fixture overhead. This is a consistency test under contention. DJ-25 owns sustained throughput, soak, restoration and production latency measurements.

### Diagnostic history

The following temporary jobs exited 1. No assertions or production controls were removed to achieve a pass.

- [Preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53178074152) generated the initial Django migration using `call_command("makemigrations", "playback", dry_run=True, verbosity=3)`. The Ruff diff identified model layout changes.
- [Service and schema run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53178647611) showed five files requiring formatting. The generated PATCH schema also needed to require the entire checkpoint. The serializer extension now declares the required inputs and disallows unknown fields.
- [Domain run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202566681) passed 19 tests and flagged test formatting. [API run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202812964) found two errors among 25 tests. Returning a bare error string from the custom DRF input validator broke conversion to the serializer error dictionary. Field-shaped validation errors now produce HTTP 400. API and test formatting was applied.
- [Expanded run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53203086956) passed the 27 tests and schema comparison but flagged one expression for formatting. The source candidate includes the Ruff layout and the original validation script.

## Security, data and rollback

The initial migration depends on `content.0004_organization_publication` and the swappable Django user. The second migration adds lease ownership checks, one-way revocation and progress version guards. PostgreSQL rejects invalid position and completion bounds and cross-owner references. The tests reverse and reapply the empty app and refuse populated reversal. On an empty disposable database inspect `python manage.py migrate playback zero --plan` first. With data present, disable new traffic, preserve history, deploy compatible code and roll forward. No legacy data was imported.

All BFF, grant and programme resolvers used here are local fixtures or the approved local policy. Store timestamps and progress as private personal records. Require current owner, installation, eligibility and resource before disclosure. Retain only opaque identifiers. Apply account deletion and legal holds under ADR 0004. Expired guest history has a batch purge command. See the [operating rules](PLAYBACK.md).

The Listener BFF and resource owners must supply verified server contexts and qualify the actual issuer, guest and device mappings before route activation. DJ-15 owns queue order and the transactional guest merge coordinator. DJ-16 owns editorial chapters. DJ-19 owns consented analytics. DJ-21 and the media owner supply programme descriptors. DJ-22A owns advanced controls, markers, offline devices, casting and quality preferences. DJ-23 owns historical migration and client compatibility. DJ-24 must exercise real integrations. DJ-25 and DJ-26 retain operational and release qualification. No Rust runtime is required to persist independent on-demand progress. EC-ADR-11 and EC-ADR-18 remain unratified, and no cross-service timing guarantee is claimed.

## Reviewer verification

1. Inspect the linked source comparison, migration graph, current tracker, [playback rules](PLAYBACK.md) and private schema. Confirm the normal URL configuration has no new reachable playback endpoint.
2. Use a clean checkout with full history and disposable services configured as in the [application workflow](../../.github/workflows/django-greenfield.yml). From `src/` run the following.

```sh
export DJANGO_SETTINGS_MODULE=config.settings.test
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_playback tests.test_playback_api --verbosity 2 --noinput
uv run --locked --group jobs python manage.py spectacular --urlconf api.v1.playback --validate --fail-on-warn --file /tmp/playback.yaml
diff -u ../contracts/playback/v1/openapi.yaml /tmp/playback.yaml
CONTRACT_BASE_REV=096b25e5076f6eea970cd296396a4ed549f609c1 ./scripts/check.sh
```

3. Verify that a transfer keeps one position, the old device cannot advance it, and an authorized rewind persists. Check that entitlement expiry removes the item from continuation. Repeat the guest merge and compare the surviving user positions and device records.
4. Inspect the guest and programme fixtures and compare their scope to the real integration gates. The Flutterwave attempt is separate and does not supply payment qualification evidence.

## Programme status

- **Approved (21)** — DJ-00 through DJ-12 and DJ-06A through DJ-06H.
- **Ready for review (1)** — DJ-14, awaiting human approval.
- **Blocked (1)** — DJ-13. Local work and ADR 0010 are accepted. Real sandbox qualification is authorized and outstanding.
- **Ready and unstarted (3)** — DJ-16, DJ-17 and DJ-21.
- **Awaiting dependencies (15)** — DJ-15, DJ-18 through DJ-20, DJ-22A through DJ-22F and DJ-22 through DJ-26. Human approval of DJ-14 would make DJ-15 and DJ-19 eligible. No subsequent task has started.
