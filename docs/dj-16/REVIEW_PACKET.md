# DJ-16 review packet · Transcripts, chapters and accessibility

**READY_FOR_REVIEW · 2 January 2027.** DJ-16 awaits human review. The [tracker](../../IMPLEMENTATION_TRACKER.md) records the reviewer's approval of DJ-15 and [start of this concern](https://github.com/Leydotpy/90-Nutmegs-db/commit/62d07231e4516d667916dae021db7ffec724578a). Both prerequisites were approved before work began. See [DJ-10 processing](../dj-10/REVIEW_PACKET.md) and [DJ-12 entitlements](../dj-12/REVIEW_PACKET.md).

## Baseline and authority

- Branch `rewrite/django-greenfield`. Base [`249f5d34bfe3fce5385955c15c5d364c1fca4998`](https://github.com/Leydotpy/90-Nutmegs-db/commit/249f5d34bfe3fce5385955c15c5d364c1fca4998). The [previous application run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53207866618) passed 376 tests. Tested source [`fa7cfc4452f32200beb0823efef6f6cdddd94a8a`](https://github.com/Leydotpy/90-Nutmegs-db/commit/fa7cfc4452f32200beb0823efef6f6cdddd94a8a) · [source comparison](https://github.com/Leydotpy/90-Nutmegs-db/compare/249f5d34bfe3fce5385955c15c5d364c1fca4998...fa7cfc4452f32200beb0823efef6f6cdddd94a8a). The final documentation commit supplies this packet, the [operator guide](TRANSCRIPTS.md) and tracker evidence.
- The cloud executor failed to initialize. Its local worktree and uncommitted files were inaccessible. Work used the GitHub connector on the existing branch with exact parent checks, non-forced ref updates, changed-path checks and byte comparisons against the remote source. Tests ran on clean GitHub Actions checkouts. Reference points remain `codex/approved-sf00-sf06` at `9c7c94e595c127f035e5a5a5043f5e22df627bf6` and `review/greenfield-safe-amendment-v2` at `85d53a37a3251be450534f78f208e1d29a7eaee5`.
- The [brief](../../agents/DJ-16_transcripts_chapters_and_accessibility.md), [domain model](../dj-01/DOMAIN_MODEL.md), [identity contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md), [ADR 0003](../adr/0003-http-and-compatibility.md), [ADR 0004](../adr/0004-data-lifecycle.md), [ADR 0005](../adr/0005-media-and-jobs.md) and [GF-A3](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A3.md) govern the change. The [trace](../TRACEABILITY.md) and [source map](../SOURCE_SECTION_MAP.md) select SF-15 and SF-44 at the historical reference, Part I §11 and §50 phase 10, Part II §§34–35 and phase 16. EC-ADR-10 through EC-ADR-19 remain proposals. Scope stayed within DJ-16 and its required test support. No legacy runtime, historical migration or production data was imported.

## Ownership and changed files

| Area | Change |
|---|---|
| [Transcript domain](../../src/domains/transcripts) | `models.py`, `authority.py`, `validation.py`, `editorial.py`, `jobs.py`, `selectors.py`, `retention.py`, package initializers, `0001_initial` and `0002_guards` own edition versions, editorial history, private text and application of accepted results. |
| [Configuration](../../src/config) | `settings/base.py` registers the app. `transcripts.py` binds Studio authority and the exact approved master and publication ticket. Existing platform editing and qualified identity checks remain authoritative. |
| [DJ-09 media](../../src/domains/media) | `models.py`, `intents.py` and `0004_private_text` add a transcript document role with a private JSON derivative intake. DJ-09 verifies and retires bytes. |
| [DJ-10 processing](../../src/domains/processing) | `profiles.py`, `commands.py` and `0003_text_operations` admit three existing v1 operations under DJ-16 control. Job state, attempts, cancellation, deadlines, leases, quotas, outbox and result acceptance stay with their approved owners. |
| [Listener views](../../src/api/v1/transcripts.py) and [OpenAPI](../../contracts/transcripts/v1/openapi.yaml) | Isolated five-route GET profile. No deployed route, public schema, DJ-04 wire definition, DJ-05 event or identity policy change. No new runtime dependencies. |
| [Tests](../../src/tests) | `test_transcripts.py` and `test_transcripts_api.py` add 25 cases. `test_isolation.py` checks the target module and migration graph. `test_identity.py` updates the expected database inventory. |
| [Test settings](../../src/config/settings/test.py) and [runner](../../src/tests/runner.py) | After tests finish, use the existing migration statement timeout for database teardown. [One runner test](../../src/tests/test_runner.py) verifies the boundary, restoration and failure propagation. |

## Acceptance evidence

| Requirement | Verification |
|---|---|
| Timings, language and versioning | [EditorialTests](../../src/tests/test_transcripts.py) exercises invalid tags, non-integer and overlapping spans, overflow, chapter ordering, Unicode speakers, wrong source revision, rejection, self-approval denial and correction without a publication gap. |
| Translation, summary and human review | Human and generated revisions reference the approved canonical UUID. Translation preserves exact segment timings. Corrections retain lineage. A replacement invalidates dependent publications. Generated work is private until a different authorized person approves. |
| Result versus human edit | [ProcessingTests](../../src/tests/test_transcripts.py) races two PostgreSQL transactions. Exactly one draft commits at the expected edition version. The other gets `stale_version`. A superseded output is queued for removal without erasing the winning human edit. |
| GF-A3 job boundary | Simulated speech and AI results traverse real domain admission, leases, inbox and media registration. Tests cover changed retry input, orphan job refusal, replay, wrong build, changed policy, excess cost, corrupted bytes, provenance mismatch, bad timestamps and cancellation. [DJ-10 regressions](../../src/tests/test_processing.py) also cover authorization, checksums, crash/retry, deadlines, competing completions and stale attempts. |
| Deletion and optional caption failure | A late speech result after source withdrawal is quarantined with `WITHDRAWN`, its job cancelled and the output queued for removal. Verified master replacement blocks review. Bounded cleanup erases segments, chapters and summaries and invalidates requests. Failed optional caption work leaves the workflow `PARTIAL` and the master `READY`. |
| Premium access, accessibility and API | [TranscriptAPITests](../../src/tests/test_transcripts_api.py) exercises separate transcript rights, revocation with streaming still allowed, wrong tenant and master, lost publishing authority, inaccessible drafts, scope loss, withdrawal, private responses, search, signed pagination and the 20-query ceiling on the first fixture page. It checks UTF-8 voice labels, escaping, WebVTT and SubRip timing, exact seek offsets and replacement cursor conflicts. `TranscriptContractTests` validates the schema and verifies the routes are absent from the public URL configuration. |
| Integrity and rollback | PostgreSQL rejects span changes, out-of-bounds inserts, identity changes to a revision, removal of published cues, missing job context and rollback over populated editions. `MigrationTests` reverses the empty transcript schema and reapplies it. |

## Commands and results

GitHub Actions ran from `src/` with CPython 3.14.8, Django 5.2.20, uv 0.12.23, PostgreSQL 17.12 and Valkey 8.1.12. The cache and job broker use separate services. Results with overlapping test selections are reported separately.

| Run and source | Evidence |
|---|---|
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258934363) at [fa7cfc445](https://github.com/Leydotpy/90-Nutmegs-db/commit/fa7cfc4452f32200beb0823efef6f6cdddd94a8a) | `./scripts/check-issuer.sh` exited 0. Four deadline tests and 13 issuer protocol tests passed. |
| [MFA, BFF and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258934433) at [fa7cfc445](https://github.com/Leydotpy/90-Nutmegs-db/commit/fa7cfc4452f32200beb0823efef6f6cdddd94a8a) | `./scripts/check-mfa.sh` with `controls`, `storage`, `bff`, `staff` and `lifecycle` separately exited 0 with 11, 10, 16, 20 and 5 tests respectively. |
| [Focused commands](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53256597897) at [4b32e79ad](https://github.com/Leydotpy/90-Nutmegs-db/commit/4b32e79ad5fa63c3d61f9d79c7cc4a745ce24b45) | The four commands below exited 0 including 58 tests in 26.619 seconds. The overall diagnostic job exited 1 on Ruff formatting of the test file. That formatting was applied. The full suite also covers a superseded output, an unexpected worker build and the database teardown timeout. |
| [Application and runtime images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258934368) at [fa7cfc445](https://github.com/Leydotpy/90-Nutmegs-db/commit/fa7cfc4452f32200beb0823efef6f6cdddd94a8a) | The standard [`./scripts/check.sh`](../../src/scripts/check.sh) exited 0. All 402 application tests passed in 235.196 seconds. Statement coverage was 90% overall and 97% for the transcript API. Locked installs, `pip check`, Ruff format and lint, mypy (157 files), descriptor compatibility, generated bindings, `git diff --check`, database checks, migration drift, clean apply, teardown, public OpenAPI comparison, three pip-audit runs and the scoped secret scan passed. [CI](../../.github/workflows/django-greenfield.yml) also passed `docker compose --profile jobs --env-file .env.example config --quiet`, web, worker and events image builds, transport isolation checks and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci`. All exited 0. |

Focused commands used the CI test settings and a temporary `evidence` directory.

```sh
git -C .. diff --check 249f5d34bfe3fce5385955c15c5d364c1fca4998 HEAD
uv run --locked --group jobs python manage.py spectacular --urlconf api.v1.transcripts --validate --fail-on-warn --file "$evidence/text.yaml"
diff -u ../contracts/transcripts/v1/openapi.yaml "$evidence/text.yaml"
uv run --locked --group jobs python manage.py test tests.test_transcripts tests.test_transcripts_api tests.test_processing tests.test_isolation --noinput --durations 4
```

### Diagnostic history

Earlier CI runs used temporary commands in `src/scripts/check.sh` for migration generation, format diffs, focused tests and schema comparison. They reported failures. The final script matches the baseline byte for byte.

- [First model check](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255344944) exited 1 on a reverse relation colliding with `AssetVersion.revision`. Disabling the unused reverse relation fixed it.
- [Migration preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255433781) produced the Django migrations and exited 1 on formatting. The [issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255433830) and [MFA](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255433806) jobs exited 1 on the expected drift before those migrations were committed. The [next application run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255652701) applied them without drift and exited 1 on formatting. The [issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255652661) and [MFA](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255652678) workflows passed at that migration checkpoint.
- [Initial domain run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53255983030) exited 1 with two failures in 21 tests. Corrected the migration ancestry assertion for organization publication and the late result assertion to check the durable DJ-10 quarantine record. Narrowed nullable types and corrected formatting.
- [Domain repeat](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53256208224) passed 24 focused tests and [API preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53256402578) passed 29. Both jobs exited 1 on typing and formatting. Typed the two different projected row shapes as read-only mappings and applied Ruff's changes. The next focused job passed mypy, schema comparison and tests as recorded above.
- The [first standard run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53256961994/attempts/1) and [retry](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53256961994/attempts/2) at [29c7cb800](https://github.com/Leydotpy/90-Nutmegs-db/commit/29c7cb800fe9c3dbe19c3560f06f2fe5556dce01) each passed all 401 tests, in 225.295 and 265.116 seconds respectively, then exited 1 on `DROP DATABASE`. A [temporary monitor](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258174914) saw only the administrative teardown command in its samples and the same timeout after 401 passing tests in 302.838 seconds. Those runs stopped before coverage reporting, audits and builds.
- The test runner now applies the existing 120-second migration statement limit only during database teardown. Ordinary test and application queries keep the five-second statement limit. The two-second lock limit remains in force. Django still drops the disposable database and any error fails the run. The temporary monitor was removed. No timeout or SQL change applies to the deployed backend.

## Security, operations and rollback

- Platform edits use the existing live catalogue and media grants. Studio edits and approvals check current stewardship, the exact approved master, publication ticket, actor and capability. A user cannot approve their own draft. The API rechecks the DJ-12 transcript decision on each request, including captions, summaries and subsequent pages. It returns private, non-cacheable responses. Keep text, speaker labels, query strings and author identities out of telemetry. Once an authorized reader has downloaded text, subsequent revocation cannot recall those bytes.
- The migration sequence extends two media role constraints and the processing operation allowlist. Five new tables bind private content to the edition, source and episode revision. Locks and expected versions serialize decisions. Unique indexes restrict active publications. Database triggers protect history and accepted source linkage. A deferred trigger requires the specialized job and request to commit together. The existing migrations are unchanged.
- To roll back, disable this profile and new work, drain or isolate attempts, preserve the database and storage evidence and reconcile late events. Never roll a populated schema back to earlier operation or media choices. Prefer forward repair. Only the empty transcript schema reversal was exercised. No live upgrade, data migration, production rollback or disaster recovery run was attempted. See [invalidation and operations](TRANSCRIPTS.md#invalidation-and-operations).
- **Qualification boundary.** Real PostgreSQL, Django, the installed issuer and the isolated local client harness were exercised. The storage and processor tests use fixtures, simulated events, a test policy and synthetic build identifiers. No real ASR, translation, summarization, private object retrieval, remote deletion or production Listener client was qualified. There is no production processor binding, public route, scheduler installation, inference SDK or fake fallback.
- DJ-24 needs worker, storage, identity and Django owners to prove the [private artifact and context handoff](TRANSCRIPTS.md#private-artifact) with approved provider consent, pinned builds, expenditure enforcement, real BFF authentication, verification, recovery and removal receipts. Human review is required for any wire extension. Direct video processing and organization dispatch remain unavailable. Client accessibility and assistive technology checks also remain external. DJ-25 owns load, privacy, alerting and restore evidence. DJ-26 owns release approval. No production readiness claim follows from these checks.

## Reviewer verification

1. Check the source comparison above and the [isolated contract](../../contracts/transcripts/v1/openapi.yaml). Confirm that only the profile exposes those paths. Compare the unchanged public `src/openapi.yaml` and the DJ-04/05 contracts.
2. Follow [Develop and verify](../../src/README.md#develop-and-verify) on a disposable checkout and dedicated database. From `src/` run `uv run --group jobs --env-file .env ./scripts/check.sh`. For the focused commands use `DJANGO_SETTINGS_MODULE=config.settings.test`, a temporary directory in `evidence` and the same test environment.
3. In the editorial and API cases, compare a stream-only reader with a reader granted transcript access. Check withdrawal, changed scopes, cross-tenant denial and the previous revision cursor. Inspect the language, Unicode speaker and millisecond timestamps on both caption formats.
4. Review the race, duplicate, wrong-build, late deletion, optional failure and cleanup cases. Confirm there is no public output before a distinct publisher approves it. Check the retained evidence and rollback refusal before evaluating the [remaining worker requirements](TRANSCRIPTS.md#request-a-specialist-result).

## Programme status

- **Approved (23)** — DJ-00 through DJ-12, DJ-06A through DJ-06H, DJ-14 and DJ-15.
- **Ready for review (1)** — DJ-16. No DJ-16 approval has been recorded.
- **Blocked (1)** — DJ-13 needs [real merchant evidence](../dj-13/BILLING.md#real-sandbox-handoff). Authorization is already recorded.
- **Ready (5)** — DJ-17, DJ-19, DJ-20, DJ-21 and DJ-22A. DJ-17 is next in order.
- **Awaiting prerequisites (11)** — DJ-18, DJ-22B through DJ-22F, DJ-22 and DJ-23 through DJ-26. DJ-16 approval would unlock DJ-18 and DJ-22B.

No later concern was started. The [implementation tracker](../../IMPLEMENTATION_TRACKER.md) remains authoritative.
