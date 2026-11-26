# Historical requirements traceability

Source: [original source-section map](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/SOURCE_SECTION_MAP.md), [original master](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md), [concern manifest](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/CONCERN_MANIFEST.md). The matrix maps all historical concerns, not a substitute for their detailed requirements. DJ-00 must verify at requirement level and record additions/omissions. The greenfield decision overrides legacy refactor mechanics; product and safety requirements remain.

| Original | Subject | New concern(s) |
|---|---|---|
| SF-00 | Baseline & repository characterization | DJ-00, DJ-01, DJ-23 |
| SF-01 | Characterization tests | DJ-00, DJ-02, DJ-23 |
| SF-02 | Settings & secrets | DJ-02, DJ-03 |
| SF-03 | Dependency/runtime isolation | DJ-02, DJ-03, DJ-04, DJ-10 |
| SF-04 | Legacy framework/API removal | DJ-00, DJ-01, DJ-02, DJ-23 |
| SF-05 | Identity/auth | DJ-02, DJ-06A–H, DJ-06, DJ-23, DJ-24, DJ-25 |
| SF-06 | Content & sports canonicalization | DJ-00, DJ-01, DJ-07, DJ-08, DJ-23 |
| SF-07 | Commercial models | DJ-12 |
| SF-08 | Access policy | DJ-12 |
| SF-09 | Billing/webhooks | DJ-13 |
| SF-10 | Playback progress | DJ-14 |
| SF-11 | Queue | DJ-15 |
| SF-12 | Library | DJ-15 |
| SF-13 | Media assets/Cloudflare | DJ-04, DJ-09, DJ-24 |
| SF-14 | Direct upload/delivery | DJ-09, DJ-10, DJ-24 |
| SF-15 | Transcription/AI baseline | DJ-04, DJ-10, DJ-16, DJ-24 |
| SF-16 | Community | DJ-17 |
| SF-17 | Analytics/events | DJ-04, DJ-05, DJ-19, DJ-24 |
| SF-18 | Discovery/recommendations | DJ-04, DJ-18, DJ-24 |
| SF-19 | Offline/DRM | DJ-12, DJ-22A, DJ-23 |
| SF-20 | Core hardening | DJ-01, DJ-22, DJ-25, DJ-26 |
| SF-21 | Compute topology | DJ-03, DJ-05, DJ-25 |
| SF-22 | Data service hosting | DJ-03, DJ-25 |
| SF-23 | Edge/storage security | DJ-09, DJ-24, DJ-25 |
| SF-24 | Networking/secrets | DJ-03, DJ-25 |
| SF-25 | IaC/CI/CD | DJ-03, DJ-25 |
| SF-26 | Backup/restore | DJ-23, DJ-25 |
| SF-27 | Observability/capacity | DJ-03, DJ-05, DJ-19, DJ-25 |
| SF-28 | Production infrastructure gate | DJ-22, DJ-25, DJ-26 |
| SF-29 | Advanced player | DJ-14, DJ-22A, DJ-22 |
| SF-30 | Smart library/downloads | DJ-15, DJ-22A, DJ-22 |
| SF-31 | Cross-device playback | DJ-14, DJ-22A, DJ-22 |
| SF-32 | RSS/OPML | DJ-20, DJ-22 |
| SF-33 | Clips/quote cards | DJ-10, DJ-22B, DJ-22 |
| SF-34 | Video podcasts | DJ-10, DJ-22B, DJ-22 |
| SF-35 | Football intelligence | DJ-08, DJ-18, DJ-22C, DJ-22 |
| SF-36 | Semantic search | DJ-18, DJ-22C, DJ-22 |
| SF-37 | Notifications/home | DJ-18, DJ-22D, DJ-22 |
| SF-38 | Creator analytics | DJ-19, DJ-22E, DJ-22 |
| SF-39 | Networks/teams/packaging | DJ-11, DJ-12, DJ-22 |
| SF-40 | Live podcasting | DJ-04, DJ-21, DJ-22, DJ-24 |
| SF-41 | Matchday rooms | DJ-17, DJ-21, DJ-22F, DJ-22 |
| SF-42 | Listener recaps | DJ-19, DJ-22E, DJ-22 |
| SF-43 | Connected devices | DJ-14, DJ-22A, DJ-22 |
| SF-44 | Translation/accessibility/AI | DJ-16, DJ-22F, DJ-22, DJ-24 |
| SF-45 | Final hardening | DJ-23, DJ-25, DJ-26 |

## Identity override
All historical Clerk-specific runtime assumptions (including master identity baseline, JWT/JWKS and provisioning implementation clauses) are superseded by the native Django/allauth ADR. Preserve equivalent or stronger account, social auth, permissions, session, data lifecycle and audit behavior; map historical subject/IDs only for migration. DJ-00 must read the full original specification and record exact affected clauses. Do not reinterpret legacy approval as new identity acceptance.
