# DJ-15 review packet · Queues, library and listening intent

**READY_FOR_REVIEW · 1 January 2027.** Human review of DJ-15 is pending. The reviewer approved [DJ-14](https://github.com/Leydotpy/90-Nutmegs-db/commit/4fd99763fa9ea29063a52a6ebed0cbe006043483), the only prerequisite. The [tracker](../../IMPLEMENTATION_TRACKER.md) records this approval at [the start of DJ-15](https://github.com/Leydotpy/90-Nutmegs-db/commit/2fc6118ee913a015354d164ffda3cdc52ca29778). DJ-19 also became eligible.

## Baseline and authority

- Branch `rewrite/django-greenfield`. Base [`4fd99763fa9ea29063a52a6ebed0cbe006043483`](https://github.com/Leydotpy/90-Nutmegs-db/commit/4fd99763fa9ea29063a52a6ebed0cbe006043483). The preceding [application run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53203282767) passed 351 tests. [Tested source](https://github.com/Leydotpy/90-Nutmegs-db/commit/6fdea52ba911763723b4f3578342bb66b421b1e3) · [Scoped comparison](https://github.com/Leydotpy/90-Nutmegs-db/compare/4fd99763fa9ea29063a52a6ebed0cbe006043483...6fdea52ba911763723b4f3578342bb66b421b1e3). The final documentation checkpoint adds the guide, this packet and the tracker result.
- The cloud workspace failed to initialize. No local worktree or uncommitted files could be inspected. Work used the GitHub connector with a fresh branch comparison, the preceding tree, exact parent, non-forced updates and remote readback. Validation used GitHub Actions clean checkouts. The protected references `codex/approved-sf00-sf06` at `9c7c94e595c127f035e5a5a5043f5e22df627bf6` and `review/greenfield-safe-amendment-v2` at `85d53a37a3251be450534f78f208e1d29a7eaee5` were unchanged.
- The [brief](../../agents/DJ-15_queues_library_and_listening_intent.md), [domain owners](../dj-01/DOMAIN_MODEL.md), [identity contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md), [ADR 0003](../adr/0003-http-and-compatibility.md), [ADR 0004](../adr/0004-data-lifecycle.md) and [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) govern the implementation. The [trace](../TRACEABILITY.md) and [source map](../SOURCE_SECTION_MAP.md) select SF-11, SF-12 and SF-30 at the historical reference. These cover Part I §§13, 14, 35.4, 45 and 50 phases 7–8, Part II §§7–8 and phase 2. No legacy applications, migrations, data or deployed aliases were imported.
- Work is confined to listening intent. DJ-13 has separate payment evidence requirements. The reviewer has already accepted its local work and authorized ADR 0010 and sandbox qualification. The [second attempt](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202345174/attempts/2) completed four SDK fixture tests and exited 1 on incomplete protected inputs before contacting Flutterwave. See the [operator handoff](../dj-13/BILLING.md#real-sandbox-handoff). No payment code changed.

## Files and ownership

| Files | Responsibility |
| --- | --- |
| [Library](../../src/domains/library/) · `__init__.py`, `models.py`, `migrations/__init__.py`, `0001_initial.py`, `0002_guards.py` · [settings](../../src/config/settings/base.py) | The library app owns 11 tables. Commands lock the account or guest queue before editing its library. The guest parent doubles as the consumed proof receipt. |
| `commands.py`, `ordering.py`, `collections.py`, `intent.py`, `handoff.py`, `selectors.py` | Versioned mutations, ordered membership, private folders, smart rules, independent intent, authenticated merge and scoped pages. |
| [Content selectors](../../src/domains/content/selectors.py) | Share DJ-07's existing public release predicates for set-based reads. Existing catalogue signatures and policy are preserved. |
| [Listener endpoints](../../src/api/v1/library.py) · [OpenAPI](../../contracts/library/v1/openapi.yaml) | Isolated DRF profile reusing the DJ-14 server principal. Twenty-seven paths. No public route activation or new identity issuer. |
| [Domain tests](../../src/tests/test_library.py) · [HTTP tests](../../src/tests/test_library_api.py) · [binding test](../../src/tests/bff/library_checks.py) · [BFF qualification script](../../src/scripts/check-mfa.sh) | PostgreSQL and DRF coverage, plus an opt-in exercise of the DJ-06F adapter. |
| [Identity inventory](../../src/tests/test_identity.py) · [app isolation](../../src/tests/test_isolation.py) · [football rehearsal](../../src/tests/test_football.py) | Exact table inventory, swappable identity, migration ancestry, legacy import checks and restoration of dependent migrations after rolling back football in tests. |
| [Listener guide](LIBRARY.md) · this packet · [tracker](../../IMPLEMENTATION_TRACKER.md) | Client behavior, decisions, operational limits and review evidence. |

## Acceptance evidence

| Requirement | Checks and result |
| --- | --- |
| Queue order and conflict handling | `QueueTests` exercises every queue command, deduplication, two concurrent inserts, concurrent moves and concurrent same-key shuffle. One writer per version commits. Duplicate delivery returns the same result. Two unique constraints protect episode and position. Stale edits fail with 412. |
| Verified guest preservation and replay | `HandoffTests` and `GuestLibraryChecks` cover an issued reference, wrong owner, unclaimed, changed, expired and consumed proof, concurrent claim, an account edit racing login and rollback after missing playback scope. Existing order wins, unseen episodes append once and personal folders, lists, bookmarks and pins survive. Account decisions take precedence. |
| Privacy and atomic moves | `LibraryTests` checks foreign folder and playlist IDs, a direct cross-owner SQL write, a smart membership SQL write, validation failures and rollback after the destination fails. `LibraryAPITests` verifies private responses, protected detail locations, malformed inputs, missing credentials, retry, stale preconditions and concealed objects. |
| No drift across owners | Queue shortcuts only change order. Saved notes never change progress. Follows leave paid subscriptions alone. Bulk inbox changes validate all rows. Regeneration preserves decisions. Smart lists read DJ-14 progress. Automatic selection rotates with recent releases and preserves manual pins. Two overlapping guest and account policies reconcile in one transaction. |
| Bounded selectors | Signed private cursors reject tampering, expiry, changed order, changed history and cross-owner reuse. Tests cap a queue page at 10 SQL statements and a smart page at 16 including transaction and authority checks in these fixtures. These are regression ceilings. Production SLOs require DJ-25 measurement. |
| GF-A4 outage and isolation | `test_duplicate_merge_during_outage_preserves_order_progress_and_pins` supplies a local unavailable programme descriptor. Playback is denied. Concurrent merge and retry succeed, the account checkpoint remains authoritative and a subsequent checkpoint leaves queue order unchanged. No live projection, payment service, processor, broker or Rust runtime can write library order through this interface. |
| Migration and compatibility | Empty reverse/reapply and populated-rollback refusal on PostgreSQL. No drift or public schema change. `LibraryContractTests` validates the isolated schema, authentication, write headers, errors and disabled public routes. |

## Commands and results

GitHub Actions used CPython 3.14.8, uv 0.12.23, Django 5.2.20, PostgreSQL 17.12 and separate Valkey 8.1.12 services for the cache and broker. The commands below ran under `src/`. Counts exclude repeated checks and the independent DJ-13 attempt.

**455 distinct tests passed** across the application (376), issuer (17) and MFA, BFF and staff (62) suites. This includes 20 library domain and migration cases, 5 HTTP and contract cases, and the additional DJ-06F binding case. No skips were reported in the final suites.

| Qualification | Evidence |
| --- | --- |
| [DJ-06D](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53205452262) at `8457f9e` | `./scripts/check-issuer.sh` exited 0 with 4 deadline and 13 issuer protocol cases. |
| [MFA, SSO, BFF and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53206011942) at `17b8f97` | `./scripts/check-mfa.sh` ran `controls`, `storage`, `bff`, `staff` and `lifecycle`. Each exited 0. The suites passed 11, 10, 16, 20 and 5 tests, including the added DJ-06F binding case. These two identity workflows are path-filtered. Neither ran again on later application-only edits. |
| [PostgreSQL regressions](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53206566642) at `a285220` | `uv run --locked --group jobs python manage.py test tests.test_library tests.test_isolation tests.test_identity --noinput --durations 4 --verbosity 2` exited 0 with 28 tests. |
| [Focused profile](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53206809724) at `4c96977` | `git -C .. diff --check 4fd99763fa9ea29063a52a6ebed0cbe006043483 HEAD`, `uv run --locked --group jobs python manage.py spectacular --urlconf api.v1.library --validate --fail-on-warn --file "$evidence/library.yaml"`, `diff -u ../contracts/library/v1/openapi.yaml "$evidence/library.yaml"` and `uv run --locked --group jobs python manage.py test tests.test_library tests.test_library_api --noinput --durations 4` exited 0. All 23 cases then present passed. The full suite includes two subsequent policy tests. |
| [Final application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53207866618) at `6fdea52` | The standard [`./scripts/check.sh`](../../src/scripts/check.sh) exited 0. All 376 application tests passed in 205.224 seconds. Statement coverage was 89% overall and 95% for the library API. Locked installs, pip check, Ruff format and lint, mypy (147 files), contract compatibility, generated bindings, `git diff --check`, database checks, migration drift, clean apply, public OpenAPI comparison, three pip-audit runs and scoped secret scan passed. [CI](../../.github/workflows/django-greenfield.yml) also passed `docker compose --profile jobs --env-file .env.example config --quiet`, web, worker and events image builds, transport isolation checks and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci`. All exited 0. |

### Diagnostic history

Intermediate CI runs reported outstanding formatting and type issues as failures. [Schema preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53205336519), [schema registration](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53205452340) and [commands](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53205809527) each exited 1 on formatting. [Selectors](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53206011949) also exposed nullable rule handling. [The first database test attempt](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53206337852) exited 1 while PostgreSQL restarted during test database creation. No test result from that attempt was counted. The fresh run passed all 28 selected cases and flagged a DRF field name collision in the API. The final transfer contract uses `source_playlist` and `target_playlist`. The focused profile job exited 1 on API test formatting. The generator, diff and 23 tests passed individually. The standard [check script](../../src/scripts/check.sh) was restored byte-for-byte. The [first full application run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53207006333) exited 1 after five of 376 tests reported a missing library table. Reversing football also reverses its dependent library migrations. The rehearsal restored only the football app, leaving later tests without those tables. Its cleanup now restores and verifies every original migration leaf. Existing rollback and populated-data refusal assertions are preserved.

## Data, rollback and next gates

- The [guide](LIBRARY.md) covers cursor restart, strong validators, retry windows, capacity conflicts, unavailable items, enrollment, retention and rollback. All account and guest data is private. The trusted adapter must check current proof, identity and audience locally. Purge expired credentials in the identity owner and expired library parents and receipts in the library owner. The one queue lock trades parallel writes within an account for consistency across moves and login.
- Keep the isolated profile disabled and preserve populated tables during rollback. Only disposable empty databases can reverse and reapply. The schema is additive. There is no production migration, new grant registration or legacy route change. Review the conservative public-only selection rule, account priority on duplicate follows, latest-100 refresh, seven-day proof bound and 24-hour command window before activating any client.
- Real PostgreSQL, installed Django and the opt-in DJ-06F binding adapter were exercised. The product tests use synthetic local Listener grants, media fixtures and an unavailable programme descriptor. No production Next.js client, media runtime or external identity, billing, storage or broadcast provider was tested for DJ-15. The GF-A4 evidence owner here is the Django library. EC-ADR-10 through EC-ADR-19 remain proposals.
- DJ-22A retains actual offline licensing, storage and device behavior. DJ-23 owns legacy conversion. DJ-24 must qualify actual BFF credentials, media and providers. DJ-25 owns rate and capacity targets, load and soak tests, purge scheduling, erasure verification, backup recovery and operational rollback. DJ-26 owns release approval. These gates are still open.

## Reviewer verification

1. Compare the base and source above. Confirm that the public URL configuration, approved identity and playback implementations, previous migrations, payment code, DJ-04/05 contracts and historical references are unchanged.
2. On a dedicated disposable PostgreSQL setup following [the project instructions](../../src/README.md), run `uv run --group jobs --env-file .env ./scripts/check.sh`. Inspect the isolated schema and focused command above. Use `./scripts/check-mfa.sh bff` in the qualification environment for the real guest binding adapter.
3. Walk through the race and outage tests in `HandoffTests`. Verify an unchanged account order followed by unseen guest IDs, one consumed proof, independent progress, replay rejection for a different owner and complete rollback on lost scope.
4. In `LibraryAPITests` inspect the strong validator, 428, 412, 409 and private 404 responses. In `LibraryTests` check owner isolation, failed transfer rollback, query ceilings, regenerated inbox decisions and pins. Confirm migration reversal is refused on populated data.
5. Review [the tracker](../../IMPLEMENTATION_TRACKER.md). Record approval separately after review.

## Programme status

- **Approved (22)** — DJ-00–DJ-12, DJ-06A–DJ-06H and DJ-14.
- **Ready for review (1)** — DJ-15. No approval is recorded for this concern.
- **Blocked (1)** — DJ-13 requires real merchant evidence.
- **Ready (4)** — DJ-16, DJ-17, DJ-19 and DJ-21.
- **Awaiting prerequisites (13)** — DJ-18, DJ-20, DJ-22A–DJ-22F and DJ-22–DJ-26.

Approval of DJ-15 would also make DJ-20 and DJ-22A eligible. DJ-18 still requires DJ-16. No subsequent concern has started.
