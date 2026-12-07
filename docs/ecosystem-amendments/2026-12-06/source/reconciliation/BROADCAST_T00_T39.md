# Original 40-task broadcast crosswalk
All source requirements remain traceable to original archive. Reassignment is not completion; each owner reviews original exact acceptance checks and maps omissions before implementation. Existing tracker approvals, if any, must be independently verified.
| ID | Original task file | Proposed primary owners | Reconciliation rule |
|---|---|---|---|
| T00 | T00_repository_audit.md | MC-00 | Inventory all owners, preserve refs |
| T01 | T01_contracts.md | CT-00–04 / GF-A2 | Existing v1 stays authoritative |
| T02 | T02_main_models.md | GF-A5 | Main LivePublication; no MCP ORM |
| T03 | T03_media_models.md | MC-01 | Operational state only |
| T04 | T04_authorization.md | ID-A1 / MC-02 / GF-A5 | Scope, tenancy, grant enforcement |
| T05 | T05_broka_delivery.md | BR-A1 / MC-06 | Durability and sequence |
| T06 | T06_control_api.md | MC-02 | Idempotent control API |
| T07 | T07_main_integration.md | GF-A5 | Main projection and client |
| T08 | T08_reconciliation.md | MC-03 / SO-A1 | Fenced reconciliation |
| T09 | T09_ingest.md | MR-03 / SD-A1 | SRS input and readiness |
| T10 | T10_timeline.md | MR-04 / CT-03 | Programme clock/epoch |
| T11 | T11_media_graph.md | MR-01/02 | Persistent graph; SO delegates |
| T12 | T12_streaming_adapter.md | SO-A2 / PL-A1 | Optional Streaming not HLS default |
| T13 | T13_signalling.md | SG-A0–3 / PL-A0 | Rust signalling; preserve parity |
| T14 | T14_hls.md | MR-07 / SD-A1 | Standard HLS |
| T15 | T15_playback.md | GF-A5 / LF-A1 / MC-05 | Playback authorization and descriptors |
| T16 | T16_recording_r2.md | MR-08 / SD-A0 / MC-06 | Durable recording master |
| T17 | T17_assets_stream.md | MP-02/03 / MC-06 / GF-A3 | Representation readiness separate |
| T18 | T18_episode_policy.md | GF-A5 | One selected draft; no auto publication |
| T19 | T19_core_vertical_slice.md | G6 / MC-07 | Real end-to-end core milestone |
| T20 | T20_studio_commands.md | MC-04 / CS-A1 | Studio operations |
| T21 | T21_contribution.md | SG-A1/2 / PL-A0 / MC-05 / LF-A3 | Contribution placement and grants |
| T22 | T22_composition.md | MR-04 / BG-02 | Canonical geometry |
| T23 | T23_audio.md | MR-06 / CS-A2 | Programme/return mix |
| T24 | T24_studio_frontend.md | CS-A1/2 | Producer UI |
| T25 | T25_realtime.md | GF-A4 / LF-A2 / BR-A2 | Product interactions, selected cues only |
| T26 | T26_graphics_domain.md | MC-04 / CT-02 / BG-00–06 | Graphics domain state vs library |
| T27 | T27_graphics_runtime.md | MR-05 / BG-08/09 | Hybrid renderer |
| T28 | T28_llhls_dvr.md | SD-A2 / LF-A1/2 | Qualified LL-HLS and DVR |
| T29 | T29_captions.md | MP-04 / LF-A2 | Timed captions / specialist services |
| T30 | T30_recording_derivatives.md | MP-02/03 / GF-A3 | Recording derivatives |
| T31 | T31_restream.md | MR-07 / SD-A2 | External outputs |
| T32 | T32_placement.md | MC-03 / SO-A1 / MR-02 | Canonical placement and fenced executor |
| T33 | T33_resilience.md | MR-09 / MC-03 / SO-A3 | Recovery and explicit interruption |
| T34 | T34_retention.md | MC-06 / MP-03 / GF-A6 | Retention / deletion / hold |
| T35 | T35_creator_experience.md | CS-A3/4 / AD-A1–3 / LF-A4 | Interfaces |
| T36 | T36_observability.md | MR-09 / JS-A0 / AD-A1 / GF-A6 | Monitoring and budgets |
| T37 | T37_migration_release.md | GF-A6 / SO-A3 / MC-07 | Migration/release not automatic |
| T38 | T38_qualification.md | G6–G8 / MC-07 | Actual integrated acceptance |
| T39 | T39_handover.md | G8 / MC-00/07 | Audited handover and source evidence |
