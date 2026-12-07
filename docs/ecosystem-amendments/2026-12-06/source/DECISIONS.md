# Architecture decision register
## Adopted directions (human selection, 2026-12-05)
| ID | Direction | Binding effect |
|---|---|---|
| EC-ADR-01 | Independent Django Media Control Plane | Canonical persistent live operational control, not media hot path |
| EC-ADR-02 | Rust + GStreamer live production | Native media engines; no temporary Python implementation intended for rewrite |
| EC-ADR-03 | Separate offline workers | Independent job pools; no live contention by default |
| EC-ADR-04 | Hybrid renderer | Native fallback + rich browser-based graphics; application layer separate |
| EC-ADR-05 | Hybrid delivery | HLS/LL-HLS audience; WebRTC contributors; optional Janus Streaming general-purpose |
| EC-ADR-06 | SRS external ingest | Adapter boundary; not compulsory for all media |
| EC-ADR-07 | Shared media infrastructure | Product-neutral core; independent deployment and tenant boundaries |
| EC-ADR-08 | Broka | Preserve existing working Python event contracts; qualify Rust interoperability |
| EC-ADR-09 | Reconcile packs | Do not reset trackers, duplicate owners or discard historical requirements |

Namespace EC-ADR avoids collision with greenfield ADR 0008/0009. Adopted directions do not override approved local security or wire contracts without review.

## Supplementary proposals (NOT ratified)
| ID | Proposal | Gate to resolve; safe interim |
|---|---|---|
| EC-ADR-10 | Independent media-contracts repository | G1; retain greenfield v1 authority, draft extensions only |
| EC-ADR-11 | Canonical programme clock | G2; test clock mapping in isolated POC |
| EC-ADR-12 | Isolated production process and fenced execution | G2; single local test production, no production failover claim |
| EC-ADR-13 | Configurable programme output profiles | G2; fixed single output for POC |
| EC-ADR-14 | Direct VideoRoom and advanced mix-minus | G3; qualify direct return in private test, no backstage leakage |
| EC-ADR-15 | Direct scoped Rust upload + pycflare control | G4; test with disposable bucket, no production credentials |
| EC-ADR-16 | One durable production broker | G1/G4; Redis Streams compatibility baseline, no broker switch |
| EC-ADR-17 | Co-located graphics frame transport | G2; bounded local appsrc POC, measure copies, no network frame bus |
| EC-ADR-18 | Playback-aligned events + optional realtime match centre | G5; design prototype, no spoiler or timing guarantees until tested |
| EC-ADR-19 | Parallel workstreams / vertical milestone | G0; default sequential per project; cross-project parallelism only with human approval |

Review each relevant proposal with alternatives, cost/security, migration, test and rollback. Do not treat this table as adopted, nor block unrelated greenfield tasks on approval. Visual design selections (multiple themes, hybrid layouts/typography, three scorebugs, original motion, hybrid listener UI, seven ad formats) are adopted directions, not final assets.
