# DJ-00 repository audit

The greenfield review starts from the human-approved SF-06 source at `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. It supplies evidence of observable behavior, schema and migration obligations. The uploaded v1.1 pack governs the proposed backend. The historical application, SF ledger and historical branches are preserved.

## Source and branch custody on 26 November 2026

| Source | Immutable commit | Finding |
|---|---|---|
| GitHub `codex/approved-sf00-sf06` | `9c7c94e595c127f035e5a5a5043f5e22df627bf6` | SF-06 approval entry and latest approved domain changes. Selected reference. |
| GitHub `codex/approved-sf00-sf05` | `7ba8eba69b3eb027cd4f1b1f60f3dc50c5f997bb` | Predecessor, approvals for SF-00 through SF-05. |
| GitHub `main` and the supplied local branch `work` | `4fa0e0ef0f401fb4b83b5ebf2fd88a4efc93253c` | Relative to the common base, updates the liveness expectation and the test-only cache namespace. |
| GitHub `work` | `f7af0155f6cb7ece89290324f78e5e4f09cbe2e6` | Updates the liveness expectation only. Its tip differs from local `work`. |
| Shared ancestor | `e24ff2e9c9ae7ecb563215f1cfc4f1b6e6687c6e` | Original SF-00 inventory snapshot. |

The approved tip is two commits ahead and one behind each of remote main and remote work. The approved side changes 190 paths against the common ancestor. Approved liveness already reports `90Nutmegs`. The cache-name change only distinguishes local test caches. Neither difference calls for merging the historical lines.

The original checkout at `/workspace/90-Nutmegs-db` had one worktree, a clean index and no untracked files. The four remote heads above contained no rewrite branch. The supplied checkout had no existing greenfield tracker. The approved ledger lists SF-07, SF-10, SF-16 and SF-17 as eligible at its cutoff. Conversation history references further local SF work. No additional patch, dirty worktree or separate checkpoint containing that work was available in the supplied repository. It stays outside the approved baseline. Any later-supplied snapshot can be inventoried separately by hash before a migration decision.

The rewrite resides in a separate clone at `/workspace/90nutmegs-greenfield`, on `rewrite/django-greenfield` based on the approved tip. The clone has a separate object store and index. The pack's `README.md` is installed as `GREENFIELD_README.md`. Three existing control documents share pack paths: `AGENTS.md`, `CODEX_START_PROMPTS.md` and `docs/DEPENDENCY_MAP.md`. Their historical versions are available at the approved commit. All other pack files are additions. The SF ledger, scoped briefs, source map and master remain readable at their original paths.

**Proposed layout for review.** Keep the historical refs as immutable comparison inputs. Keep audit evidence and controls on this rewrite branch. Reserve `src/` for DJ-02 after DJ-01 approval. The eventual target needs independent settings, import root, credentials, database and migration history. DJ-23 can read a separately restored source through an explicit legacy-ID crosswalk. A future release uses a separately approved cutover. No merge, deletion, deployment or database cutover is part of this audit.

## Requirements provenance

| Item | Recorded value |
|---|---|
| Uploaded greenfield pack v1.1 SHA-256 | `94fc950eb8969672e4e66a5d49de0973455e1d1c94d9558d1bdedee4c9fd4fae` |
| Historical Git blob, master specification | `bcda1f24bf86e1501a5816287890217aeedc29ec` |
| Master SHA-256 from independent Git stream and working file | `e4cf7f962f62c9f9e97bf60440019b9cf3c0302e46e2c3c433541c561fd39eeb` |
| Expected SHA-256 in the historical sidecar | `f17c7bb0bf30a0ffeb9db57ed30a2fcd9a96ada162e110bb82f80ed4f1f0d62c` |
| Historical source map / approval ledger Git blobs | `26554dc622b81e9aaea16a3040ac34440cb4a216` / `a1415f062dff5b80d22a174b9d8a817e927b834f` |

The master returned identical bytes from the SF-05, SF-06, main and remote work tips. The historical sidecar names a file in the original packager's filesystem. That original package was unavailable. The cause of the mismatch is unknown. The reviewer can accept the pinned Git bytes as the scope reference or supply an authenticated original for comparison. Both hashes travel with the review. [Pinned master](https://github.com/Leydotpy/90-Nutmegs-db/blob/9c7c94e595c127f035e5a5a5043f5e22df627bf6/docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md)

## Runtime and consumer inventory

The approved tree has 578 tracked files, 505 under `app/`. Its locked environment ran with CPython 3.14.8, Django 5.2.17, DRF 3.18.0, Celery 5.6.3 and django-clerk-sdk 1.0.0. The historical pycflare dependency is pinned at `f214c80de3843d47f0593386a60169c77e8bc801`. Separate media/recommendation extras and launch commands exist. Optional heavy workers still share the legacy application. These pins describe the reference environment.

| Measurement | Approved checkout | Interpretation |
|---|---:|---|
| Registered apps | 47 | 28 repository apps plus 19 dependency/framework apps. SF-00 previously counted 67 registrations before SF-04 removed API-only registrations. |
| Registered models | 107 | 88 repository plus 19 dependency models, including the user model. Excludes abstract, auto-created through tables and unregistered definitions. |
| Disk migrations | 110 | 50 repository and 60 dependencies. SF-00 had 49 repository migrations. Includes SF-06's category migration. |
| Non-admin resolver leaves | 174 | Two probes and 172 DRF leaves including format variants, router roots, schema and duplicate patterns. A leaf count does not count distinct product operations. |
| Task definitions / decorated receivers | 9 / 16 | Includes legacy helper or maintenance tasks. Decoration alone does not establish scheduling, registration or guaranteed delivery. |
| Selected integration import sites | 32 | Static locations across production modules. SDK imports include optional worker paths and fallback implementations. |

The [registry snapshot](inventory.json) lists app names, model/table names, model-local fields, declared relationships, named indexes/constraints, disk migrations, task definitions, decorated receivers and selected imports. The [resolver snapshot](routes.json) preserves order, method/action maps and static permission declarations. Per-request policy, staff checks, CSRF, object visibility and provider callback checks must also be traced in views/services. Django admin uses model registration and local staff permissions. Its registered model list has separate legacy coverage in `app/conf/fixtures/api_structure_sf04.json`.

| Surface | Observed use | Rewrite dependency |
|---|---|---|
| Web REST and dashboard REST | Published show/episode reads, gated media, profile/queue/progress, staff sports/content/commerce/editorial writes, dashboard schema and Giffy callback | Migrate intentional methods, statuses, identifiers and authorization. Track affected clients before changing paths. |
| Frontend consumers | Backend tests and URL names establish expected contracts. No listener/studio/admin Next.js source, package manifest, deployed traffic or client version inventory was present in the pinned backend. | DJ-06F/DJ-23 need evidence from all three BFF owners. DJ-24/26 need actual integration and cutover evidence. |
| Celery/beat and signals | Audio processing, CloudFront cookie rotation, offline packaging and expiry, trending and Postgres affinity tasks. Receivers include audio dispatch, match initialization, queue handoff, entitlement invalidation and entity codes. | DJ-05/10 own durable publication, deduplication and accepted job results. DJ-08/12/15 own their explicit transactions. |
| Object storage, Images and Stream | `apps/media/providers/cloudflare.py` implements upload intents, metadata/status, promotion, delivery, deletion and webhook verification. `media/storage.py` also signs S3/CloudFront capabilities. Streaming handlers still call the compatibility signing path. | DJ-09 owns asset IDs and refs. DJ-12 decides access and DJ-24 qualifies provider operations. Establish object/variant equivalence before retiring aliases. |
| Transcription, images, offline and editorial | FFmpeg, managed OpenAI/Google transcription, chapter utilities, boto3 packaging and outbound webhooks exist. Giffy creates/fetches banner jobs and ingests callbacks. FAISS/sklearn occur in recommendation workers/training. | Move execution behind owned, versioned interfaces. Verify origin, attempt, cost and output before changing product state. |
| Data/services | SQLite/locmem and eager workers in tests. PostgreSQL/Redis are production configuration dependencies. Billing has a transaction ledger and card-related models, without a routed payment-provider lifecycle. | Database isolation, replay, hosted checkout, broker recovery, real provider access and restore are separate gates. |

## What the seven historical approvals established

| Approval | Evidence retained | Consequence for greenfield |
|---|---|---|
| SF-00 | Inventory, incomplete baseline checks and checksum discrepancy | Preserve the record and remeasure on the selected commit. |
| SF-01 | Real URL, HTTP, ownership and transaction characterizations. The original packet passed 298 tests. | Reuse supported journeys as compatibility oracles. Correct the defective requests listed below. |
| SF-02 | Environment parsing, trusted origins/proxies, secure cookies, secret rotation and redacted logging | Require fail-closed settings and log redaction for new roles. |
| SF-03 | Locked role dependencies, deployment commands, probes, worker routing and isolation limits | Qualify new role/runtime combinations in the target. |
| SF-04 | Normal Django registration and URL includes, resolver/admin parity | Preserve deployed behavior and move clients through an explicit version/compatibility plan. |
| SF-05 | Verified subject lookup, local permission checks, staff audit/privacy, real login rotation | Translate the verified mapping and ownership invariants to native identity. |
| SF-06 | Stable show/episode/season identifiers, legacy child bridge, publication/access fields, sports links, optional category tier, audit command | Carry identifiers and explicit release policy in the crosswalk. Financial eligibility cannot be inferred from editorial taxonomy. |

The dated approvals, reviewer notes and exact file lists are in the [pinned SF ledger](https://github.com/Leydotpy/90-Nutmegs-db/blob/9c7c94e595c127f035e5a5a5043f5e22df627bf6/SANFOOTBALL_IMPLEMENTATION_STATUS.md). They establish the historical reference only.

## Supported behavior and observed failures

Eight synthetic HTTP captures exercise public playback, premium metadata/preview, denied HLS, progress isolation and liveness. A second file captures the actual relationship graph used to generate them. Random UUIDs are normalized consistently across the rows. Metadata/history projections are explicitly marked, paths with generated IDs use aliases, and the signed URL is a reserved test value. Media transfer and externally verified identity are outside these captures. [HTTP examples](fixtures/http.json) · [Data relationships](fixtures/data.json)

| Normal request or check on SF-06 | Observed outcome | Required disposition |
|---|---|---|
| Authenticated follow POST with valid podcast | 500, but subscriber relation changes from absent to present | DJ-15 must give explicit idempotent follow/unfollow outcomes. Never treat a failed response as safe to retry a toggle. |
| Authenticated followed-podcast listing | 500 calling missing manager method | Provide an owner-filtered list in DJ-15. |
| Progress PATCH with only seconds | 500 on missing completion key. Both fields together give 200. | DJ-14 must define omission semantics and preserve checkpoint ownership. |
| Resolve dashboard episode/audio detail | DELETE binds first. PATCH at the duplicate pattern is unreachable. | DJ-09/11/23 need an unambiguous method map with object-level permissions. |
| Anonymous clear of session queue | 401 despite model support for guest queues | DJ-15 defines explicit guest mutations and server-side owner binding. |
| Login rotates a real Django session | SF-05 tests pass on this checkpoint for transfer of its guest queue, rejection on failed login and safe account switching. | Preserve the handoff once. Bearer-only and three-BFF guest merge require target qualification. |
| Transcription failure followed by processed flag | Source in `apps/media/audio/tasks.py` catches a generation error before setting `audio.processed`. No paid provider called. | DJ-10/16 need independent validated outputs, attempts and failure states. |
| Concurrent queue/progress updates, billing webhooks, generic comment target checks, recommendation SQL and custom offline licenses | Legacy tests and source document gaps. The local suite cannot establish production concurrency, complete provider flows or deployed rights. | DJ-12–19/22A/23 must reconcile owners and exercise these cases on applicable backends. |

The [measured defect observations](observations.json) are diagnostic evidence. They are deliberately excluded from the eight positive/denial compatibility examples.
