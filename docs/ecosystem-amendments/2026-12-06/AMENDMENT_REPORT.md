# Greenfield Safe Amendment Overlay v2.0 review

**Submitted for human review · 7 December 2026.** The amendment applies the adopted ecosystem boundaries to future Django work. The review branch is `review/greenfield-safe-amendment-v2`, based on the published, post-DJ-06H checkpoint `78d23bec8cd90afc2ec4ce6d2335a1d700217e08`. The human decision requested here is whether to integrate this documentation. Starting DJ-06 and ratifying any supplementary proposal each require a separate decision. [Checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/78d23bec8cd90afc2ec4ce6d2335a1d700217e08) · [Effective instructions](README.md) · [Review branch comparison](https://github.com/Leydotpy/90-Nutmegs-db/compare/rewrite/django-greenfield...review/greenfield-safe-amendment-v2)

## Checkpoint and source evidence

The review began with clean greenfield and review worktrees at the same commit. The historical SF-00–SF-06 checkpoint is `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. The live ledger has 41 IDs, 14 human approvals and 27 unstarted concerns. Its original rows, evidence links and reviewer notes are preserved byte for byte. Protected Git object IDs provide an independent comparison with the checkpoint.

| Protected path | Git object at checkpoint and review |
|---|---|
| `IMPLEMENTATION_TRACKER.md` | `233cca22be2716d78adfb0df142376a6549ec727` |
| `src/`, including application code, migrations, tests, lockfiles and generated clients | `f953959351073480fa4a6f5cea919ba0cf9f388b` |
| `contracts/`, including identity/BFF/staff contracts, Protobuf baseline, registry and fixtures | `36a546107f2ac3599fdd131e93111eb1ee2e1bce` |
| `docs/adr/`, local ADR 0001 through 0009 | `9a9c8d84e0e94d3061bbe0fbd108e9fc4f31551e` |

The two product migration heads at this checkpoint are `identity.0006_account_lifecycle` and `events.0002_operator_access`. Django 5.2.19 uses django-allauth 65.23.1 in the application. Qualification uses 65.23.1+nutmegs.2 for the reviewed recovery-code behavior and Django OAuth Toolkit 3.4.1 for the issuer. The provider inventory pins pycflare 0.0.1 and JRTC 3.3.0 as inspected artifacts. Actual storage and live service qualification belongs to DJ-24.

The supplied `90Nutmegs_Greenfield_Safe_Amendment_Overlay_v2.zip` passed ZIP integrity checks. Its SHA-256 is `2c796f5098fe80d3e05ddb66b724c05e02640228d6ffe4484ae64f43f669f8a8`. All 20 members were read and are retained beneath `source/`. The submitted nested `AGENTS.md` is stored as `PACK_GUIDE.md` to keep the repository's active instruction discovery unambiguous. Its contents are byte-identical. The separately available v1.1 archive matched the inventory's SHA-256, `94fc950eb8969672e4e66a5d49de0973455e1d1c94d9558d1bdedee4c9fd4fae`.

| Supplied files | Disposition |
|---|---|
| [README](source/README.md), [safe resume](source/SAFE_GREENFIELD_RESUME.md) | Applied current-checkpoint inspection, separate review branch, approval preservation and just-in-time reading. The archived prompt requires an explicit resume. |
| [Master architecture](source/MASTER_ARCHITECTURE.md), [decisions](source/DECISIONS.md), [gates](source/GATES.md), [review template](source/REVIEW_PACKET_TEMPLATE.md) | Reconciled ownership and evidence with local controls. The decision register identifies adopted directions 01–09 and proposals 10–19. The local review template carries the applicable evidence fields. |
| [Source inventory](source/reconciliation/SOURCE_INVENTORY.md), [T00–T39 broadcast crosswalk](source/reconciliation/BROADCAST_T00_T39.md) | Preserved provenance and all 40 original task-to-owner mappings. The source inventory describes a larger bundle and identifies the latest Listener donor as missing. This ZIP contains the crosswalk and provenance records. External owners must verify the original briefs, revisions and builds at their applicable gates. |
| [Pack guide](source/packs/greenfield/PACK_GUIDE.md), [concern map](source/packs/greenfield/CONCERN_MAP.md), [resume prompt](source/packs/greenfield/START_PROMPT.md), [task index](source/packs/greenfield/TASK_INDEX.md), [manifest](source/packs/greenfield/manifest.json) | Checked the source map against every live DJ ID. Manifest `PROPOSED` labels describe amendment references. The existing tracker remains the sole ledger. |
| [GF-A0](source/packs/greenfield/tasks/GF-A0.md), [GF-A1](source/packs/greenfield/tasks/GF-A1.md), [GF-A2](source/packs/greenfield/tasks/GF-A2.md), [GF-A3](source/packs/greenfield/tasks/GF-A3.md), [GF-A4](source/packs/greenfield/tasks/GF-A4.md), [GF-A5](source/packs/greenfield/tasks/GF-A5.md), [GF-A6](source/packs/greenfield/tasks/GF-A6.md) | GF-A0 covers this documentation review. The table below maps the other references directly into pending briefs. Their original prerequisites and stop conditions control execution. |

## Instructions superseded or clarified

| Previous wording or possible conflict | Instruction for this repository | Requirement preserved |
|---|---|---|
| The v1.1 installation starts DJ-00 from a new worktree. The submitted pack also describes initializing a new project's tracker. | Resume from the actual greenfield head when directed. The historical pack is already installed. | Human approvals, all original IDs, evidence and Git history. |
| The architecture overview spoke of an issuer still to be qualified. The ecosystem supports reuse of identity. | Django Auth and allauth retain the account boundary. DJ-06D qualified the single DOT 3.4.1 issuer in isolation. DJ-06 checks its integration. A later extraction or activation needs its own decision. | Three BFFs, scoped tokens, live authorization, MFA, staff controls, revocation and recovery. |
| The diagram sent browser live transport to a generic Media Control Plane and the DJ-21 wording grouped session, pipeline and recording state together. | Main Django owns editorial `LivePublication`. Independent Media Control owns persistent desired state, placement, generations and recording registration. The leased orchestrator reports observations, the runtime applies the graph, and signalling owns Janus. | The original live domain owns the product schedule, roles, projection and recording-to-Episode workflow. There is one placement authority. |
| A completion event could be read as authority to publish an Episode. | Verify and select the immutable recording, deduplicate the operation and create exactly one draft. Publication still requires editorial authority and rights checks. | Content ownership, private preview/backstage, authenticated ordered events, deletion and media lineage. |
| DJ-10 said to provide fake services and DJ-24 said to replace them. The submitted materials suggest a future shared contract repository and a production broker choice. | Local checks use test-only ports. Production fails closed. DJ-24 requires real adapters and builds. DJ-04 remains the wire authority and DJ-05 retains its qualified transport. A new interface needs a separately reviewed extension. | Binary compatibility, old readers, producer/audience rules, outbox/inbox, acknowledgement after commit and real provider gates. |
| Broad GF-A4 ranges overlap DJ-16 and the T25 interaction handoff. Some GF-A headers use prerequisite ranges spanning several DJ briefs. | Use the exact 41-concern map and the live DJ row. GF-A3 governs DJ-16, GF-A4 governs community moderation, and GF-A5 consumes selected cues. DJ-08 keeps only its original DJ-07 prerequisite. | Independent work stays eligible according to the existing graph. |
| The source calls G0–G8 proposed coordination checkpoints and describes future milestones and candidate performance budgets. | Name the evidence required for the selected capability. Measure it on specified builds, hardware and network. Human reviewers decide which advanced profiles and targets apply. | DJ-22 remains its original gate. DJ-24, DJ-25 and DJ-26 retain actual integration, operations and release criteria. |

**Local ADR reconciliation.** ADR 0001 retains source/runtime isolation, ADR 0003 the API and compatibility rules, and ADR 0004 the transaction, erasure, hold and audit requirements. ADR 0005 already requires private uploads, verified bytes, external processing and a unique recording-to-draft operation. The amendment identifies the external owners and their evidence. ADRs 0002, 0006 and 0007 and the approved identity concerns retain native identity, browser proofs and safe social binding. ADR 0008 governs issuer qualification and ADR 0009 the one-way recovery-code provider. All nine local decision files and the historical review packets retain their checkpoint contents. [Local decisions](../../adr) · [Identity architecture](../../IDENTITY_ARCHITECTURE.md) · [Qualified interfaces and all six v1 routes](README.md#qualified-interfaces)

## Files and pending concerns

| Existing instruction file changed | Purpose |
|---|---|
| [AGENTS.md](../../../AGENTS.md) | Adds the amendment to the governing read list with local security, contract and approval precedence. |
| [ORCHESTRATOR.md](../../../ORCHESTRATOR.md) | Distinguishes local contract work, an actual blocker and cross-project qualification. Routes contract changes to scoped review. |
| [GREENFIELD_README.md](../../../GREENFIELD_README.md), [CODEX_START_PROMPTS.md](../../../CODEX_START_PROMPTS.md), [CHANGELOG.md](../../../CHANGELOG.md) | Identifies the installed pack, documents this revision and points future resumes to the effective instructions. |
| [docs/ARCHITECTURE.md](../../ARCHITECTURE.md) | Updates the media path and distinguishes the qualified single issuer from activation. |
| [docs/QUALITY_GATES.md](../../QUALITY_GATES.md), [review packet template](../../../templates/REVIEW_PACKET.md) | Requires capability-specific qualification, measured results, outstanding checks and a completed/pending list. |

The new documentation consists of this report, the [operative supplement](README.md) and the 20 source members listed above. Each of the following existing briefs has a scoped instruction. The original objectives, historical product requirements and approval gates still apply.

| Pending brief | Reference | Effect at execution |
|---|---|---|
| [DJ-06](../../../agents/DJ-06_identity_authentication_and_authorisation.md) | GF-A1 | Existing PostgreSQL, actual issuer, three-client and predecessor acceptance. Separate authorization to start. |
| [DJ-07](../../../agents/DJ-07_podcast_season_and_episode_domain.md) | GF-A4 | Content owns the Episode draft and editorial release. |
| [DJ-08](../../../agents/DJ-08_football_taxonomy_and_sports_metadata.md) | GF-A2 | Football provider IDs, event provenance and corrections. |
| [DJ-09](../../../agents/DJ-09_media_asset_ownership_and_storage.md) | GF-A2 | Scoped upload intents, immutable references, real checksum evidence, denied private access. |
| [DJ-10](../../../agents/DJ-10_media_processing_orchestration.md) | GF-A3 | Job, attempt and result ownership, independent workers, partial outputs and tombstones. |
| [DJ-11](../../../agents/DJ-11_creator_accounts_networks_and_publishing.md) | GF-A4 | Creator stewardship and editorial authority through a recording handoff. |
| [DJ-12](../../../agents/DJ-12_plans_memberships_subscriptions_and_entitlements.md) | GF-A4 | Product policy for protected playback, participation and sponsor eligibility. |
| [DJ-13](../../../agents/DJ-13_billing_and_payment_integration.md) | GF-A4 | Payment reconciliation and its sandbox stay independent of ad cues. |
| [DJ-14](../../../agents/DJ-14_playback_progress_and_listening_sessions.md) | GF-A4 | Authoritative progress through seek, reconnect and programme discontinuity. |
| [DJ-15](../../../agents/DJ-15_queues_library_and_listening_intent.md) | GF-A4 | Queue order and guest merge survive media outages. |
| [DJ-16](../../../agents/DJ-16_transcripts_chapters_and_accessibility.md) | GF-A3 | Versioned captions and ASR results, existing editorial and access controls. |
| [DJ-17](../../../agents/DJ-17_community_and_moderation.md) | GF-A4 | The community owner selects and moderates cues sent to production. |
| [DJ-18](../../../agents/DJ-18_discovery_search_and_recommendations.md) | GF-A4 | Product eligibility on stale live and ranking projections. |
| [DJ-19](../../../agents/DJ-19_analytics_and_reporting_foundation.md) | GF-A4 | Consented product and sponsor reporting with deduplication. |
| [DJ-20](../../../agents/DJ-20_rss_opml_and_podcast_interoperability.md) | GF-A4 | Public feeds require published, authorized representations. |
| [DJ-21](../../../agents/DJ-21_live_broadcasting_integration.md) | GF-A5 | Editorial live publication, scoped grants, sequenced projection, one selected draft. |
| [DJ-22A](../../../agents/DJ-22A_advanced_player_downloads_and_devices.md) | GF-A4 | Authorized player descriptors and capability-aware variants. |
| [DJ-22B](../../../agents/DJ-22B_clips_quote_cards_and_video_podcasts.md) | GF-A3 | Licensed clip inputs, independent rendering and stale-result rejection. |
| [DJ-22C](../../../agents/DJ-22C_football_intelligence_and_semantic_search.md) | GF-A4 | Provider provenance and access-filtered citations. |
| [DJ-22D](../../../agents/DJ-22D_personalisation_notifications_and_highlights.md) | GF-A4 | Consent, withdrawals, audience and spoiler handling. |
| [DJ-22E](../../../agents/DJ-22E_advanced_creator_analytics_recap_and_achievements.md) | GF-A4 | Scoped, reproducible commercial reporting. |
| [DJ-22F](../../../agents/DJ-22F_matchday_experiences_and_creator_ai.md) | GF-A5 | Moderated matchday experience, private backstage and editorial AI review. |
| [DJ-22](../../../agents/DJ-22_advanced_feature_completion_gate.md) | Original gate | Trace advanced evidence to owners without adding dependency edges. |
| [DJ-23](../../../agents/DJ-23_legacy_data_migration_and_compatibility.md) | GF-A6 | Reconcile identities, broadcast and object references on an isolated migration rehearsal. |
| [DJ-24](../../../agents/DJ-24_real_external_service_integration.md) | GF-A6 | Real providers, three real BFFs, Rust/Python frames, recording, derivative and two-contributor G6 slice. |
| [DJ-25](../../../agents/DJ-25_security_performance_operations_and_deployment.md) | GF-A6 | Measured capacity, stale execution fencing, failure injection and restore. |
| [DJ-26](../../../agents/DJ-26_production_readiness_cutover_and_legacy_retirement.md) | GF-A6 | Per-capability release evidence, human cutover and separate retirement decision. |

Broadcast T02, T07 and T18 feed DJ-21's product record, adapter and one-draft rule. T15 links product playback to Media Control and the player. T17 and T30 hand off immutable representations and derivatives. T25 links community moderation and selected production cues. T34 and T36–T39 feed retention, operations, migration, qualification and handover evidence. The full T00–T39 crosswalk retains the primary owners for the other workstreams. Its external IDs confer no authority to implement those services in this repository. [Broadcast crosswalk](source/reconciliation/BROADCAST_T00_T39.md)

## Outstanding decisions

All ten supplementary proposals require individual ratification with alternatives, security, cost, compatibility, migration, test evidence and rollback. Existing local ADRs keep their original identifiers.

| Proposal | Decision and safe interim | Evidence gate |
|---|---|---|
| EC-ADR-10 | Decide whether to create a separate media-contracts repository. Greenfield v1 stays authoritative. Draft missing extensions with its owners. | G1, old/new binary fixtures and Python/Rust/TypeScript readers as applicable. |
| EC-ADR-11 | Decide the canonical programme clock and epoch mapping. Exercise discontinuity and drift in an isolated POC. | G2, measured timestamps and playback continuity. |
| EC-ADR-12 | Decide the isolated production process and which supervisor fences creation and deletion. Limit the interim to one local test production. | G2, SO-03/MR-02 ownership, stale generation and failure tests. |
| EC-ADR-13 | Decide configurable programme output profiles. Use a fixed single output in the POC. | G2, measured resource costs and compatible scene changes. |
| EC-ADR-14 | Decide direct VideoRoom returns and advanced mix-minus. Use private tests with explicit backstage isolation. | G3, real contribution, revoke/reconnect and leak denial. |
| EC-ADR-15 | Decide direct scoped uploads from Rust and the pycflare control boundary. Use a disposable bucket and least-privilege grants. | G4, real integrity, replay, expiry and deletion checks. |
| EC-ADR-16 | Decide the durable production broker. Keep the existing Redis Streams/Broka baseline and its acknowledgement semantics. | G1/G4, authenticated Rust/Python interoperability and recovery. |
| EC-ADR-17 | Decide co-located graphics frame transport. Measure bounded local appsrc transfer and frame copies. | G2, latency, backpressure and renderer failure. |
| EC-ADR-18 | Decide playback-aligned events and an optional real-time match centre. Prototype seek/reconnect and spoiler handling. | G5, actual viewer position and real BFF/player tests. |
| EC-ADR-19 | Decide cross-project concurrency and the vertical milestone. Default to sequential execution per project. | G0, explicit human authorization, independent owners and integration review. |

The adopted visual direction covers multiple themes, hybrid layouts and typography, three scorebugs, original motion, hybrid Listener UI and seven advert formats. G7 describes the candidate advanced profile, including four themes, 14 layouts, 4–9 contributors, LL-HLS/DVR, captions and multiple outputs. Final assets, supported profiles, measured targets and external build availability are still owner decisions or qualification evidence. The source's candidate latency figures are hypotheses for measurement. [Decisions](source/DECISIONS.md) · [G6–G8 evidence and measurement conditions](source/GATES.md)

## Sequence, verification and rollback

**Approved (14).** DJ-00 through DJ-05 and DJ-06A through DJ-06H. **Pending (27).** DJ-06 and DJ-07 through DJ-26, including DJ-22A through DJ-22F. Recomputing eligibility from approved parents yields DJ-06 alone. Its ledger state is `NOT_STARTED`. Human approval of DJ-06 after its own execution would make DJ-07 eligible. Installing the amendment adds no DJ task, dependency edge, Rust prerequisite, runtime activation or deployment. [Authoritative tracker](../../../IMPLEMENTATION_TRACKER.md) · [Dependency graph](../../DEPENDENCY_MAP.md)

| Verification on the review branch | Result |
|---|---|
| Source archive and mappings | ZIP CRCs and SHA-256 passed. All 20 retained files match their source bytes. The concern map covers all 41 live IDs and the broadcast crosswalk covers T00–T39. |
| Change boundary | 35 existing documentation files changed and 22 documentation files were added. All 14 approved briefs and review directories, the dependency map, migrations, tests, contracts and implementation compare equal to the checkpoint. All 27 pending briefs retain their original prerequisites, acceptance sections and stop conditions. |
| Decision and route check | The six event names in the supplement match the existing registry. The decision table contains each of EC-ADR-10 through EC-ADR-19 once. All 170 relative Markdown link occurrences in changed or added documents resolved, including local section anchors. |
| Historical and architectural verifiers | Both exited 0 before and after the amendment. DJ-00 verified 46 SF concerns, 606 scoped bullets and 733 master sections. DJ-01 verified 25 acyclic contexts, 136 singly owned concepts and 41 ER relationships. |
| Git checks | The whitespace check and protected-path comparison exited 0. The greenfield worktree stayed clean at the approved checkpoint. Verification here covers documentation integrity and dependency eligibility. Runtime suites, provider qualification and DJ-06 execution belong to their own concerns. |

Use the following read-only checks from the review checkout. `git rev-parse HEAD` identifies the candidate under review. An empty protected-path diff and matching object IDs verify that evidence and implementation bytes were preserved.

```sh
base=78d23bec8cd90afc2ec4ce6d2335a1d700217e08
git rev-parse HEAD
git diff --check "$base" HEAD
git diff --exit-code "$base" HEAD -- IMPLEMENTATION_TRACKER.md src contracts .github app docs/adr ':(glob)docs/dj-*/**' docs/DEPENDENCY_MAP.md docs/IDENTITY_ARCHITECTURE.md SANFOOTBALL_IMPLEMENTATION_STATUS.md
git rev-parse HEAD:IMPLEMENTATION_TRACKER.md HEAD:src HEAD:contracts HEAD:docs/adr
python docs/dj-00/verify.py
python docs/dj-01/verify.py
```

To verify the source copy and eligibility directly, supply the downloaded overlay ZIP as the argument. Run this from the repository root.

```sh
python - /path/to/90Nutmegs_Greenfield_Safe_Amendment_Overlay_v2.zip <<'PY'
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

archive = Path(sys.argv[1])
source = Path("docs/ecosystem-amendments/2026-12-06/source")
assert hashlib.sha256(archive.read_bytes()).hexdigest() == "2c796f5098fe80d3e05ddb66b724c05e02640228d6ffe4484ae64f43f669f8a8"
with ZipFile(archive) as pack:
    assert pack.testzip() is None and len(pack.namelist()) == 20
    for entry in pack.namelist():
        relative = entry.split("/", 1)[1]
        if relative == "packs/greenfield/AGENTS.md":
            relative = "packs/greenfield/PACK_GUIDE.md"
        assert (source / relative).read_bytes() == pack.read(entry)

tasks = {}
for line in Path("IMPLEMENTATION_TRACKER.md").read_text().splitlines():
    if line.startswith("| DJ-"):
        task, title, prerequisites, state, evidence = (cell.strip() for cell in line.strip("|").split("|"))
        tasks[task] = (re.findall(r"DJ-\d+[A-Z]?", prerequisites), state)
assert Counter(state for _, state in tasks.values()) == {"APPROVED": 14, "NOT_STARTED": 27}
eligible = [task for task, (parents, state) in tasks.items()
            if state == "NOT_STARTED" and all(tasks[parent][1] == "APPROVED" for parent in parents)]
assert eligible == ["DJ-06"]
print("20 source files verified. 14 approved, 27 pending. DJ-06 alone is eligible.")
PY
```

If the rewrite branch advances before integration, compare the new checkpoint and reapply only the reviewed documentation on a fresh branch. Resolve any changed decision or affected brief with its owner. Before integration, the reviewer can decline the patch. After integration, revert the documentation commit through normal review. Application data, service configuration and deployment require no rollback for this amendment.
