# Historical product requirements and disposition

The historical master and all 46 SF briefs were assessed against the v1.1 target. The unit of source citation is the line at commit `9c7c94e`. The [master section index](master-sections.csv) partitions the complete 9,864-line document, including tables, vocabulary, example schemas, operating constraints and acceptance scenarios. The [master clause register](master-clauses.csv) identifies individual list items, paragraphs, table rows and example blocks by their exact source span. The [SF register](sf-requirements.csv) records every scoped requirement, explicit boundary and concern-specific acceptance bullet from the 46 briefs, with its original wording, SF file/line and mapped master sections. Repeated process boilerplate across SF files is governed by the greenfield protocol.

| Disposition | Reading rule |
|---|---|
| new-build | Preserve the product, security, data or operational obligation in its owning DJ concern. Example model or API names are design input. |
| compatibility | Preserve, crosswalk or explicitly reconcile identifiers, behavior or records before switching consumers. Capture failures as corrections. |
| external | The named boundary depends on an external capability. Django still owns product policy, request state and result acceptance. Require real qualification for release. |
| retired | The specified legacy implementation or programme instruction is superseded. This classification alone never authorizes deleting data, weakening security or dropping a feature. |

Each entry has a primary disposition. When a source mixes concerns, the decisions below and the [domain matrix](DOMAIN-MATRIX.md) identify the surviving obligation and its owner. For example, the Clerk runtime is retired, its stable subject mapping is a compatibility obligation, and endpoint authorization is new-build. Django's processing state is new-build while media execution is external. The master specifies several alternative data models and providers. Those examples retain their conditional wording and require a later design decision.

| Historical concern | DJ review owners | Reconciled product or verification requirement |
|---|---|---|
| SF-00 · Baseline & repository characterization | DJ-00, DJ-01, DJ-23 | Pin source, reconcile divergence and defects, and retain an independently reproducible baseline. |
| SF-01 · Characterization tests | DJ-00, DJ-02, DJ-23 | Carry supported URL, access, publication, playback and billing invariants into target contract tests. Exclude the documented failures. |
| SF-02 · Settings & secrets | DJ-02, DJ-03 | Rebuild explicit environment settings, secure defaults, origin/proxy trust, rotation and redacted logs for each role. |
| SF-03 · Dependency/runtime isolation | DJ-02, DJ-03, DJ-04, DJ-10 | Separate web, dispatch and execution roles. Qualify target dependencies and runtime. Keep heavy media/ML outside Django workers. |
| SF-04 · Legacy framework/API removal | DJ-00, DJ-01, DJ-02, DJ-23 | Retire the obsolete loader and SF in-place removal steps. Normal URL registration, stable paths and a caller-led deprecation window survive. |
| SF-05 · Identity/auth | DJ-02, DJ-06A–H, DJ-06, DJ-23, DJ-24, DJ-25 | Retire Clerk runtime. Preserve verified subject mapping, active local user, explicit endpoint credentials, staff audit and privacy. |
| SF-06 · Content & sports canonicalization | DJ-00, DJ-01, DJ-07, DJ-08, DJ-23 | Carry show/season/episode identifiers, publication times and stable sport links. Reconcile legacy child shows. Taxonomy grants no access. |
| SF-07 · Commercial models | DJ-12 | Build separate plan, price, subscription and time-bounded grants. Inspect wrapper/AddOn data before mapping or retiring it. |
| SF-08 · Access policy | DJ-12 | Use one access decision for each action including preview, stream, download, transcript, comment and live. Revoke stale cached grants. |
| SF-09 · Billing/webhooks | DJ-13 | Use provider-hosted payments, authenticated event ingestion, replay-safe state transitions and per-currency reconciliation. |
| SF-10 · Playback progress | DJ-14 | Map progress to an owned episode checkpoint. Bind device/version and define completion, partial update and resume semantics. |
| SF-11 · Queue | DJ-15 | Use one authoritative queue order per owner, transactionally merge a trusted guest queue and deduplicate retries. |
| SF-12 · Library | DJ-15 | Map free show/entity follows, playlists, bookmarks and preferences separately from paid subscriptions. Preserve item order. |
| SF-13 · Media assets/Cloudflare | DJ-04, DJ-09, DJ-24 | Unify asset, variant and provider location. Preserve IDs/lineage and qualify pycflare against required R2, Images and Stream calls. |
| SF-14 · Direct upload/delivery | DJ-09, DJ-10, DJ-24 | Authorize direct uploads and protected delivery, verify stored bytes/callbacks and clean up expired intents and orphan variants. |
| SF-15 · Transcription/AI baseline | DJ-04, DJ-10, DJ-16, DJ-24 | Retain timecoded transcripts, captions, chapters and provenance. Engines execute independently. Django accepts versioned results. |
| SF-16 · Community | DJ-17 | Map comment/forum overlap, allowed targets, moderation, polls and unique reactions. Enforce target visibility on read and write. |
| SF-17 · Analytics/events | DJ-04, DJ-05, DJ-19, DJ-24 | Use a durable transaction-coupled outbox and idempotent inbox. Preserve privacy, correlation, recovery and bounded retries. |
| SF-18 · Discovery/recommendations | DJ-04, DJ-18, DJ-24 | Keep bounded discovery rails, editorial order and eligibility. Rebuild the search projection; evaluate heavy ranking behind a port. |
| SF-19 · Offline/DRM | DJ-12, DJ-22A, DJ-23 | Retain download intent and license history where lawful. Isolate custom DRM and verify offline expiry/revocation. |
| SF-20 · Core hardening | DJ-01, DJ-22, DJ-25, DJ-26 | Carry hardening, compatibility, data reconciliation and end-to-end gates to target domains and the release review. |
| SF-21 · Compute topology | DJ-03, DJ-05, DJ-25 | Separate web, scheduling, dispatch and execution with bounded queues, graceful drain, health and resource budgets. |
| SF-22 · Data service hosting | DJ-03, DJ-25 | Make PostgreSQL authoritative. Size pools and isolate disposable cache from durable processing and analytics. |
| SF-23 · Edge/storage security | DJ-09, DJ-24, DJ-25 | Control edge/origin access, immutable keys, retention, checksums and signed media delivery. Rehearse provider export. |
| SF-24 · Networking/secrets | DJ-03, DJ-25 | Restrict service identity, network, egress and secrets by role. Audit rotations and redact browser bundles/logs. |
| SF-25 · IaC/CI/CD | DJ-03, DJ-25 | Build environment-isolated CI and immutable release artifacts. Rehearse compatible database changes and rollback. |
| SF-26 · Backup/restore | DJ-23, DJ-25 | Require timed database, media and configuration restores with evidenced RPO/RTO and a separate recovery copy. |
| SF-27 · Observability/capacity | DJ-03, DJ-05, DJ-19, DJ-25 | Measure query and queue latency, capacity, quotas and per-media/AI cost. Exercise backlog and degraded provider behavior. |
| SF-28 · Production infrastructure gate | DJ-22, DJ-25, DJ-26 | Retain measured production acceptance and explicit exception ownership. Review maturity stages before expansion. |
| SF-29 · Advanced player | DJ-14, DJ-22A, DJ-22 | Keep player speed/skip/sleep, show overrides and markers. Clients own rendering; the backend owns preference and marker contracts. |
| SF-30 · Smart library/downloads | DJ-15, DJ-22A, DJ-22 | Keep validated smart rules, inbox/dismiss state, pins, download preferences, quotas and bulk actions. |
| SF-31 · Cross-device playback | DJ-14, DJ-22A, DJ-22 | Unify active session, device heartbeat/handoff and conflict versioning. Revoke devices and measure update load. |
| SF-32 · RSS/OPML | DJ-20, DJ-22 | Import and export interoperable subscriptions with stable IDs. Bound external fetches and protect private feed credentials. |
| SF-33 · Clips/quote cards | DJ-10, DJ-22B, DJ-22 | Validate clip bounds, rights and visibility; create render jobs, captions and deep links with stable source revisions. |
| SF-34 · Video podcasts | DJ-10, DJ-22B, DJ-22 | Authorize video variants/ingest and shared audio/video timeline. Verify completion, quality selection, cost and fallback. |
| SF-35 · Football intelligence | DJ-08, DJ-18, DJ-22C, DJ-22 | Store accepted entity mentions with source, time, confidence and durable editorial overrides. Preserve ambiguous candidates for review. |
| SF-36 · Semantic search | DJ-18, DJ-22C, DJ-22 | Retrieve cited, timestamped authorized chunks. Version embeddings, bound cost and degrade safely on provider outage. |
| SF-37 · Notifications/home | DJ-18, DJ-22D, DJ-22 | Use explicit preferences for notifications/home, deduplicate delivery and return eligible ranked highlights. |
| SF-38 · Creator analytics | DJ-19, DJ-22E, DJ-22 | Derive creator retention, listening and conversion from consented events. Enforce tenant filters and privacy thresholds. |
| SF-39 · Networks/teams/packaging | DJ-11, DJ-12, DJ-22 | Model network membership, team capabilities, ownership transfer and bundle entitlements with audit and revocation. |
| SF-40 · Live podcasting | DJ-04, DJ-21, DJ-22, DJ-24 | Django owns schedule/admission and published recording links. The media plane owns running sessions, signalling and recording. |
| SF-41 · Matchday rooms | DJ-17, DJ-21, DJ-22F, DJ-22 | Link room phases, chapters and collections to stable fixtures. Reuse moderation, queue and poll owners. |
| SF-42 · Listener recaps | DJ-19, DJ-22E, DJ-22 | Derive versioned listener recaps and achievements from eligible aggregates. Require consent, minimum data and controlled sharing. |
| SF-43 · Connected devices | DJ-14, DJ-22A, DJ-22 | Reuse device/session ownership for remote controls and handoff. Preserve data-saver and disconnected fallback behavior. |
| SF-44 · Translation/accessibility/AI | DJ-16, DJ-22F, DJ-22, DJ-24 | Translate against a specific source and language. Retain provenance, accessibility, quotas and human acceptance of AI suggestions. |
| SF-45 · Final hardening | DJ-23, DJ-25, DJ-26 | Carry security, operations, migration, rollback and product coverage into human release review. Validate callers before retiring aliases. |

## Material conflicts and scope decisions

- **Authority and programme sequencing.** The DJ tracker, dependency graph and human gates replace the SF ledger and historic phase ordering. Preserve original acceptance, privacy, safe migration, observability, cost and recovery obligations under their new owners.
- **Identity.** DJ-02 bootstraps the custom user before migrations. DJ-06A–H deliver individually reviewed identity capabilities. DJ-06 gates downstream domains. All six explicit master references to Clerk, including the surviving identity/authorization split, are reconciled in the [identity crosswalk](DOMAIN-MATRIX.md#identity-reconciliation-and-migration-feasibility).
- **In-place refactor and deletion.** Existing Django apps, database migrations, historical revisions and URLs provide evidence. The new implementation starts independently, and DJ-23/26 own data migration, compatibility windows and retirement. SF-04 already removed the dynamic loader from the approved snapshot.
- **Job execution and event publication.** Preserve durable retries, lineage, cost and idempotent state transitions. A post-commit callback alone cannot satisfy the target outbox/inbox requirement. External processors own execution, Django owns accepted results, and the live control plane owns operational sessions.
- **Production and provider assertions.** Keep PostgreSQL authority, guarded media delivery, portable data, tested restore and measured cost. The old pins, illustrative RPCs, deployment examples and local fakes provide no target capability evidence. DJ-24/25/26 own actual verification and cutover.

## Additions needed to express the rewrite

| v1.1 obligation | Historical gap or narrower evidence | DJ owner |
|---|---|---|
| Native account registration, verification, recovery, social linking, MFA/passkeys, client-specific SSO, privilege step-up, deletion and recovery for former Clerk users | SF-05 covers verified bearer/session mapping and local authorization. The three-BFF issuer and native account lifecycle need their own qualification. | DJ-02, DJ-06A–H, DJ-06, DJ-24/26 |
| Durable cross-service request/result envelopes, versioned attempts, stale result handling, cancellation, inbox/outbox and replay | SF-17 allows post-commit dispatch as an option. The historical test observes local publication. | DJ-04/05/10/24 |
| Explicit media plane ownership of sessions and signalling, plus independent processing utilities | SF-40 requires live integration and durable recording. A running media plane and its API are absent from the pinned repository. | DJ-04/21/24 |
| Independent target migrations with a durable old-to-new identity, content, media and commercial crosswalk | Earlier SF phases alter an existing Django schema in place. The new backend has its own DB identity and migration graph. | DJ-01/02/23/26 |

No historical product family is proposed for blanket deferral. Real integration, client compatibility and production retirement remain gated by the evidence in the [dependency risk register](RISKS.md).
