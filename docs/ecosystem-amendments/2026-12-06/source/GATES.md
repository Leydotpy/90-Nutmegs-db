# Cross-project qualification gates (evidence requirements, not second tracker)
All gates are proposed coordination checkpoints; local task approval remains with project tracker. A gate blocks dependent integration only, not unrelated eligible work. Human reviews evidence and supplementary ADRs before adopting new dependencies.

| Gate | Evidence required | Depends on |
|---|---|---|
| G0 inventory | Exact repo/ref, clean/dirty state, original task IDs/approvals, source hashes, overlap ledger, scope and human authorisation | none |
| G1 contracts | Owner-reviewed compatible v1 mapping; binary/golden fixtures Python/Rust/TS where needed; auth/audience and schema; broker interoperability plan; EC-ADR-10/16 decision | G0 |
| G2 production POC | Rust GStreamer real synthetic A/V, stable graph and fixed clock, local renderer bounded buffers, layout/cue tests, generation invariants, latency and failure evidence; EC-ADR-11/12/13/17 review | G0; G1 before interface freeze |
| G3 contribution | Real Janus VideoRoom forwarding, gateway grants/SDP/ICE, source readiness, backstage leak denial, revoke/reconnect, direct returns and qualified mix-minus profile per EC-ADR-14 | G1, G2; relevant JR/PL/RS tasks |
| G4 delivery/asset | SRS ingest, standard HLS manifest/segments auth, scene continuity, durable verified R2 recording, worker result and Broka end-to-end; EC-ADR-15/16 review | G1–G3 |
| G5 frontend | Real three BFF clients, playback controls, timed events and seek/reconnect, moderation/ad disclosure, production commands; EC-ADR-18 decision | G1, G4 |
| G6 core vertical slice | Two real contributors; create live publication; preview/on-air; score + lower third + solo/duo + sponsor without encoder restart/reload; HLS actual player; R2 recording; independent derivative; exactly one Episode draft, no automatic publish | G3–G5; local DJ-21 contract and real DJ-24 integration |
| G7 advanced | Qualified LL-HLS blocking reload/parts/cache, DVR, captions, four themes/14 layouts/three scorebugs/seven ads, commercial/audio policy, mix-minus where required, 4–9 contributors and multi-output profile, real failure injection | G6 |
| G8 release | DJ-24 real providers, DJ-25 performance/security/restore, DJ-26 cutover; capability-by-capability approved evidence, production rollout and rollback | G6/G7 per required release profile |

## Measurement
Candidate budgets for review, not guarantees: 1080p30 sustained; same-region command acceptance <100ms, simple graphic composed-frame update <150ms, WebRTC contribution <500ms suitable network, A/V offset around 50ms, HLS 6–15s, LL-HLS 2–5s. Measure p50/p95/p99, frame drops, CPU/GPU/memory, queue depth, clock drift, restart count, programme PTS, manifest/segment continuity, decoder recovery, actual viewer reloads. Capture hardware, versions, codecs, source count, duration and network conditions. Scene changes must not increment pipeline/encoder or delivery generation on compatible updates. Failure may require explicit controlled interruption, not fabricated continuity. Negative tests: tenant mismatch, stale lease, expired grants, renderer crash, source loss, broker redelivery, cancellation, recording integrity and storage outage. No POC synthetic evidence accepted as real provider qualification.
