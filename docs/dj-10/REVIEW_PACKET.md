# DJ-10 review packet · media processing orchestration

## Review decision

**READY_FOR_REVIEW · 1 January 2027 · Human approval pending.** The reviewer approved DJ-09 at [the baseline](https://github.com/Leydotpy/90-Nutmegs-db/commit/6a421ecf3de4382dcac44dd344050b127ca7759a). [The approval record](https://github.com/Leydotpy/90-Nutmegs-db/commit/9313693424ee5af645a3160ccf7b881a873e3d52) made DJ-10 and DJ-11 eligible. DJ-05 and DJ-09 are the approved DJ-10 prerequisites. Only DJ-10 started. See the [implementation tracker](../../IMPLEMENTATION_TRACKER.md), [brief](../../agents/DJ-10_media_processing_orchestration.md) and [source comparison](https://github.com/Leydotpy/90-Nutmegs-db/compare/6a421ecf3de4382dcac44dd344050b127ca7759a...4931da05f2c0e0c0297ce65f64edd3ee06c2a696). The result commit for application code and tests is [`4931da05f2c0e0c0297ce65f64edd3ee06c2a696`](https://github.com/Leydotpy/90-Nutmegs-db/commit/4931da05f2c0e0c0297ce65f64edd3ee06c2a696).

[GF-A3](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A3.md), [ADR 0005](../adr/0005-media-and-jobs.md), the [v1 registry and contracts](../../contracts/v1/README.md) and [DJ-05 delivery semantics](../dj-05/OPERATIONS.md) govern this boundary. [Traceability](../TRACEABILITY.md) and the [source section map](../SOURCE_SECTION_MAP.md) limited historical reads at approved SF revision `9c7c94e595c127f035e5a5a5043f5e22df627bf6` to SF-03, SF-14, SF-15, SF-33 and SF-34. Processing retains asynchronous execution, restricted access, retry and deletion behavior. Timed text and AI editorial workflows, clip rights, player behavior and publication remain with their own concerns. No legacy runtime, migration, media engine, extra queue or external project was added.

## Files and owners

| Paths | Scope |
|---|---|
| [`src/domains/processing/`](../../src/domains/processing/models.py) · `__init__.py`, `models.py`, `profiles.py`, `limits.py` | Django owns workflows, jobs, attempt evidence, fixed profile policy and platform limits. |
| [`commands.py`](../../src/domains/processing/commands.py), [`selectors.py`](../../src/domains/processing/selectors.py) | Scoped plan, output reservation, cancellation, recovery visibility, cursor paging and pressure counts. |
| [`messages.py`](../../src/domains/processing/messages.py), [`transitions.py`](../../src/domains/processing/transitions.py), [`reconcile.py`](../../src/domains/processing/reconcile.py), [`results.py`](../../src/domains/processing/results.py) | Capability checks, leased dispatch, cancellation, progress, retries, authenticated result acceptance and withdrawal. |
| `migrations/__init__.py`, [`0001_initial.py`](../../src/domains/processing/migrations/0001_initial.py), [`0002_guards.py`](../../src/domains/processing/migrations/0002_guards.py) | Add four tables including dependency edges. Protect attempt evidence, workflow identity, job profile, ordering and output lineage. |
| [`src/config/settings/base.py`](../../src/config/settings/base.py), [`test_identity.py`](../../src/tests/test_identity.py), [`test_isolation.py`](../../src/tests/test_isolation.py), [`test_media.py`](../../src/tests/test_media.py) | Register the state app, update the table and migration graph assertions and restore all migration leaves after the DJ-09 rollback exercise. No identity behavior changed. |
| [`src/tests/test_processing.py`](../../src/tests/test_processing.py), [operations guide](OPERATIONS.md), this packet and the tracker | PostgreSQL and port tests, handoff, recovery procedure and human decision record. |

## Acceptance evidence

The following cases use [the processing test suite](../../src/tests/test_processing.py). They exercise the real Django services, generated protobuf bindings, PostgreSQL, outbox, inbox and independent DJ-09 registration path with test transports.

| Requirement | Evidence |
|---|---|
| Scoped durable work, safe DAG and admission | `IntentTests` covers actor, source, target, profile and retry conflicts, cyclic and invalid dependencies, SQL guards, concurrent creation and dispatch, platform quotas, backpressure and cursor paging. The two-step report stays within seven captured queries in the fixture. |
| Execution boundary and machine identity | `IntentTests` and `RecoveryTests` exercise the audio, video and image routes, outage, wrong responder, negotiation and fail-closed production wiring. Only v1 references and capabilities enter the wire. Source inspection confirms no subprocess or media runtime in Django. |
| Only authenticated current results | `ResultTests` and `VerificationTests` reject the wrong machine scope, producer, audience, tenant, profile, causation, sibling, revision, object, type, size, duration, hash and withdrawn output. Independent verification can veto a processor success. A second editor cannot redirect an output. |
| Crash and retry | `RecoveryTests` rolls back an attempted outbox write and an interrupted result handler, reclaims identical published bytes after a lost acknowledgement, applies concurrent duplicate deliveries once and rejects a previous attempt after lease renewal. The fifth retryable failure closes the job. A broken outbox stream cannot advance into a replacement attempt. |
| Progress, cancellation and partial work | Snapshot progress cannot regress or substitute for completion. A queued cancellation emits no request. An active cancellation uses the next sequence. Both possible completion orders, an unacknowledged cancellation, absolute expiry, blocked dependencies and a failed optional waveform are tested. The verified master and accepted rendition survive optional failure. |
| Withdrawal and cleanup | The suite withdraws a master before a late result and after acceptance. It also cancels during allocation. Only a server-reserved output enters grace-period cleanup. A sibling with a matching hash is preserved. |
| Migration and compatibility | `SchemaTests` reverses an empty schema, reapplies it and verifies refusal with live rows. Isolation tests check ancestry, runtime packages and source imports. The application gate validates migration drift, v1 fixtures, descriptors, registry and OpenAPI. |

## Validation and results

The Cloud executor was unavailable. The GitHub connector provided exact parent comparisons, fast-forward updates and byte-for-byte readback on `rewrite/django-greenfield`. No local worktree was accessible or modified. The approved SF and amendment review refs matched their pinned commits. GitHub Actions used Ubuntu, Python 3.14.8, Django 5.2.20, uv 0.12.23, disposable PostgreSQL 17.12 and separate Valkey 8.1.12 cache and broker services.

**303 tests passed** across the application, issuer and staff workflows. This counts each suite once. No test skips were reported. All commands in the table exited 0. Unless specified otherwise the working directory is `src/`.

| Evidence and revision | Commands | Outcome |
|---|---|---|
| [Focused and regression run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53102004739) · `eff4ca6` | `git -C .. diff --check 6a421ecf3de4382dcac44dd344050b127ca7759a HEAD` and `uv run --locked --group jobs python manage.py test tests.test_processing --noinput` | 33 processing tests passed. The full application suite then passed. The following source commit only restored the original validation script. |
| [Final source run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53102210437) · `4931da0` | [`./scripts/check.sh`](../../src/scripts/check.sh) with the CI comparison base | 225 application tests including the 33 above, 85% statement coverage overall. Locked sync, pip check, Ruff format and lint, mypy, contract compatibility, Git whitespace, Django system checks, clean migrations and drift checks, OpenAPI validation and comparison, three strict hashed dependency audits and scoped secret scan passed. |
| Same final source run | `docker compose --profile jobs --env-file .env.example config --quiet`, web, worker and events `docker build` commands in the workflow, isolated event transport imports, `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci` | All images built and passed their checks, including web and worker runtime readiness and dependency loss and recovery. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101623281) · `ecb2e6e` | `./scripts/check-issuer.sh` | 4 grant deadline and 13 issuer protocol tests passed, with the isolated advisory check. |
| [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101623317) · `ecb2e6e` | `./scripts/check-mfa.sh` for `controls`, `storage`, `bff`, `staff` and `lifecycle` | 11 + 10 + 15 + 20 + 5 = 61 tests passed. The path-filtered issuer and staff runs used the final settings and migration files. Their identity and access code remained unchanged thereafter. |

An initial [Django dry run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53100861863) generated the initial migration. [Early schema checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101375282) exited 1 on a PostgreSQL function delimiter, with a type error in the enum conversion and format differences. Both identity jobs also failed at that migration. The corrected [focused run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101623325) then exposed a test double rejecting a wrong audience before the inbox could inspect the delivery. The fixture now separates broker audience and delivery identity. [The next run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101785688) passed 30 tests and exited 1 for formatting. All were corrected before the successful runs above. The temporary migration preview and diagnostic checks are absent from the final diff.

## Security, data and rollback

- [Operations and recovery](OPERATIONS.md) describes the actor checks, DAG semantics, deadlines, retry policy, page bounds, controls, removal race and intervention procedure. The platform tenant comes from the catalogue boundary. The application reuses the live catalogue and media editor. A separate workload identity authorizes each result. The reservation records no grant or provider secret. Long-running processing never takes place inside Django.
- A workflow owns the master revision, immutable command fingerprint and retry identity. Each job owns an operation, profile, ordered dependencies and a command sequence. Each execution has a fresh lease. A successful attempt can reference only its own independently verified private destination. PostgreSQL limits a job to one active and one successful lease. The application checks receipt identity, evidence and lease validity under locks. DJ-05 keeps the transport receipt through its replay horizon. Keep the accepted result and withdrawal evidence beyond transport pruning. Use scoped deletion and hold reviews for staff identifiers and restricted media.
- The two additive migrations depend on DJ-09 `0003_retention`. There is no data rewrite, legacy ETL, new HTTP endpoint, dependency, provider privilege, wire field or public delivery change. To roll back, pause grants and dispatch, drain or cancel attempts, reconcile in-flight events and retained derivatives, then restore the prior code with populated tables intact. Reverse only an empty disposable schema. Keep verified backups and retained receipts through reconciliation.

## External boundary and outstanding decisions

- The [ecosystem amendment](../ecosystem-amendments/2026-12-06/README.md) preserves separate worker ownership. EC-ADR-10 through EC-ADR-19 remain proposals. DJ-10 does not grant production authority or introduce a Rust dependency. The missing production processing adapter still raises `ImproperlyConfigured`. No deployment, provider mutation or change to another repository occurred.
- The local evidence uses the actual DJ-04 protobuf v1 codec and DJ-05 tables. `Worker`, `MemoryTransport` and `TestStorage` simulate control replies, attributed deliveries, direct storage I/O and independent metadata. The application regression suite uses the existing [pycflare Git pin](https://github.com/Leydotpy/pycflare/tree/f214c80de3843d47f0593386a60169c77e8bc801). The SDK itself is outside the PyPI advisory index. No real worker or provider build is claimed.
- DJ-24 must qualify pinned processor builds, authenticated broker isolation, capability negotiation, job idempotency, staging under least privilege, generation and checksum attestation, cancellation, deletion, outages and recovery with actual services. The trusted internal staging call is not a live worker credential protocol. A new transport or wire guarantee needs owner and human review before activation. The DJ-09 storage gaps remain open. [G1, G4 and G6](../ecosystem-amendments/2026-12-06/source/GATES.md) still require cross-owner wire compatibility, real worker results over Broka and a verified recording-to-derivative path. None of those integration gates is closed by this local suite. Cost telemetry belongs with the external execution evidence. DJ-25 owns load, resource budgets, alarms and restore drills. DJ-26 gates release. These checks remain unexecuted for DJ-10.
- The local limits and single-output profiles are implementation choices for review. In particular, the ten-minute attempt limit and one-hour default workflow budget need measurements against real input sizes. Extension beyond the platform catalogue, transcript semantics, public variants, live recording and entitlement decisions stays with the owning concerns.

## Reviewer verification

1. Compare the linked source revision with the approved checkpoint. Confirm the existing migration files, DJ-04/05 contracts, identity stack and validation script are unchanged. Check that the three affected tracker rows are DJ-09, DJ-10 and DJ-11.
2. Use an isolated PostgreSQL 17.12 database and separate cache and broker services. Follow the [application workflow](../../.github/workflows/django-greenfield.yml) for settings, Python and uv. With the baseline in Git history, run these commands from `src/`.

```sh
export DJANGO_SETTINGS_MODULE=config.settings.test
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_processing --verbosity 2
CONTRACT_BASE_REV=6a421ecf3de4382dcac44dd344050b127ca7759a ./scripts/check.sh
```

3. Inspect the duplicate and crash tests for a single durable application. Verify the test for optional failure retains both the master and rendition. Check the withdrawn-input case for a tombstone, quarantine digest and exactly scoped removal. Confirm no foreign sibling is retired.
4. Confirm the [issuer](../../.github/workflows/issuer-qualification.yml) and [staff](../../.github/workflows/mfa-qualification.yml) suites passed on the schema registration commit. Review the deployment guard, disabled service ports and [real qualification requirements](../QUALITY_GATES.md).
5. Review the capacity defaults, private staging authority, recovery, partial-success behavior and retention rules before approving DJ-10.

## Programme status

- **Approved (18)** — DJ-00 through DJ-09 and DJ-06A through DJ-06H.
- **Completed for human review (1)** — DJ-10. No approval has been recorded for this concern.
- **Ready (1)** — DJ-11, creator accounts, networks and publishing. Work has not started.
- **Waiting for prerequisites (21)** — DJ-12 through DJ-21, DJ-22A through DJ-22F, DJ-22 and DJ-23 through DJ-26. DJ-16, DJ-21 and DJ-22B also have other prerequisites beyond DJ-10.
