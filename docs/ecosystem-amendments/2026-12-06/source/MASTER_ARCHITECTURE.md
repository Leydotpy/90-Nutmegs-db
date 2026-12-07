# Governing architecture (candidate v2)
## Authority
Current human instructions > local approved ADRs/security contracts and adopted EC-ADRs > reviewed scoped amendment > applicable historical task. Material conflict means stop the affected concern for review, not the ecosystem. Preserve historical product behaviour unless specifically superseded. No production mutation, merging, deployment or repository creation without explicit approval.

## Ownership
| State / operation | Canonical owner | Execution / projection |
|---|---|---|
| User identity and grant lifecycle | Existing greenfield qualified identity authority until approved extraction | Reusable identity clients and Rust enforcement |
| Product profile, Podcast, Episode, LivePublication, access policies, football data, campaign eligibility | Main Django | Frontends consume read models; no foreign ORM imports |
| Live operational intent, placement, desired scene, lifecycle, durable recording registration | Independent Django Media Control | Stream orchestrator executes delegation, reports observed state |
| Reconciliation/executor operations and node-local journal | stream-orchestrator-rs | No second canonical durable BroadcastSession or independent placement authority |
| GStreamer graph, media source/audio/video/encoder runtime, actual applied revisions and clocks | media-runtime-rs | Supervised per-production execution; no direct control database writes |
| Janus sessions/handles/SDP/ICE | signalling-server-rs through jrtc-rs and plugin crates | Janus media packets bypass signalling |
| Templates/themes/design authoring | 90nutmegs-broadcast-graphics | Render adapters produce visual layers; no media decoding for overlays |
| Programme delivery manifest/segment publication | qualified delivery adapter | Media Control owns endpoint registration; SRS ingest distinct |
| Offline processing request and accepted result | Requesting control plane | Independent media-processing-rs/ASR/AI workers execute and report |
| Physical objects | Cloudflare R2 or approved storage | Immutable key/version/checksum refs, no cross-service DB access |
| Chat, polls, reactions and public comments | Product/community owner | Realtime service if needed; production receives moderated selected cues |

## Paths
Browser -> Janus VideoRoom -> qualified RTP/SRTP forwarder -> Rust/GStreamer. OBS/remote -> SRS -> runtime. Rendered transparent graphics -> bounded local graphics input -> same compositor. Encoder -> independent delivery branches -> HLS/LL-HLS/CDN; programme return via qualified WebRTC; R2 recording branch; external RTMP/SRT branches. No public dependency on Janus Streaming; retain generic plugin support. Avoid duplicated encoding for identical variants. Clean/ISO outputs selected by profile, not always enabled.

## Orchestration distinction
The recovered Rust pack already includes `stream-orchestrator-rs` SO-00–10. Do not implement it again inside `media-runtime-rs`. Media Control owns persistent desired state, generation allocation, capacity policy and authorised commands. SO may implement reconciliation loops and lease-aware execution, local observed state and dispatch to runtime, but may not independently decide canonical broadcast placement or mutate Django state outside contracts. Runtime owns process graph execution. Qualify the supervisor boundary in SO-03/MR-02; exactly one component launches a production and enforces generation on resource creation/deletion. Explicitly resolve any legacy SO assumption of durable desired state using an ADR; no parallel controllers with authority over the same resources.

## Control, events and timing
Commands: authenticated, typed, bounded deadline, idempotency key and expected revision; long work returns accepted operation ID. Durable events: outbox/inbox with producer and tenant binding, positive per-aggregate sequence, deduplication, retry and gap reconciliation. Ephemeral fader/drag/audio meters use scoped bounded channels; final committed changes reconcile through Media Control. No media bytes, raw graphics frames or ICE in business broker. Preserve existing binary `nutmegs.contracts.v1` and UUID conventions; draft compatible extensions or explicit major versions with reader-first rollout, never wholesale replacement. Programme clock/epoch maps timestamps, discontinuities and viewer position; scene revisions distinct from pipeline and delivery generations. Preview never on air. Applying a scene requires source/asset readiness, timed commit and observed acknowledgement; ordinary graphic or layout changes must not restart encoder or force reload. Failures may require controlled generation change and explicit interruption.

## Security and operations
Service identity/audience/resource grants, tenant scoping, deny by default, no broad credentials or public RTP forwarding, validate input/asset protocols, egress and renderer sandbox; isolate native faults, bounded queues and resources, audit privileged operations, private HLS manifests/segments/keys. Recording master verification independent of derivative readiness and editorial publishing. Test cancellation/deletion, retention, immutable provenance, stale worker fencing and duplicate completion. Do not imply sporting footage rights from a watch-along; use authorised media and licensed assets.

## Contract and graphics qualification
Use existing DJ-04 provider and wire evidence as baseline; supplementary contract, local frame transport, timing, worker isolation and storage ADRs remain candidate. Graphics components use versioned geometry, safe areas, theme/asset versions and state revisions. No production Chromium snapshot loop over WAN. POC first: fixed 1080p30 or scoped lower profile, measure frame copy, clock drift, latency and continuity; expand only with evidence. No temporary Python live engine. FFmpeg may be used for offline execution under Rust worker control. ASR and AI execution use appropriate separate toolchains; no forced Rust rewrite of model libraries.
