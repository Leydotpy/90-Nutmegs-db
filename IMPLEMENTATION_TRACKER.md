# Greenfield Django implementation tracker

Twenty-three of 41 concerns are APPROVED. DJ-16 is READY_FOR_REVIEW. DJ-13 remains BLOCKED on real provider evidence. DJ-17, DJ-19, DJ-20, DJ-21 and DJ-22A are READY. Eleven concerns await prerequisites.

| ID | Concern | Dependencies | State | Approval/evidence |
|---|---|---|---|---|
| DJ-00 | Legacy audit and requirements extraction | — | APPROVED | 2026-11-26 · human review and instruction to proceed · [DJ-00 review packet](docs/dj-00/REVIEW_PACKET.md) |
| DJ-01 | Target architecture and domain modelling | DJ-00 | APPROVED | 2026-11-27 · human instruction to proceed from published DJ-01 · [review packet](docs/dj-01/REVIEW_PACKET.md) |
| DJ-02 | Greenfield Django project initialisation | DJ-01 | APPROVED | 2026-11-27 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/0d2499fe848638f62294f372bf23cf2daf770f79) · [PostgreSQL CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46035332882) · [review packet](docs/dj-02/REVIEW_PACKET.md) |
| DJ-03 | Configuration, runtime and infrastructure foundation | DJ-02 | APPROVED | 2026-11-28 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/f5d45c7813f100e8038aba9cda6fdd295dee33c4) · [CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46171319262) · [review packet](docs/dj-03/REVIEW_PACKET.md) |
| DJ-04 | Shared service contracts and integration boundaries | DJ-01, DJ-02, DJ-03 | APPROVED | 2026-11-29 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/ec991b9ed66dde55e3fd637edf12c302a15c7123) · [CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46228432312) · [review packet](docs/dj-04/REVIEW_PACKET.md) |
| DJ-05 | Event infrastructure and transactional outbox | DJ-04 | APPROVED | 2026-12-01 · [implementation diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/06ec0675973a010d124a12ca21308d15d8051555...dad86054f821d546d5c21605b1c6da1d8594d52f) · [CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46619204683) · [review packet](docs/dj-05/REVIEW_PACKET.md) |
| DJ-06A | Canonical user and Django Auth foundation | DJ-02, DJ-03 | APPROVED | 2026-12-02 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/751d13086dedf5e8402e57741375062526b43950) · [CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46848255930) · [review packet](docs/dj-06a/REVIEW_PACKET.md) |
| DJ-06B | Account registration, verification, login and recovery | DJ-06A | APPROVED | 2026-12-02 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/2e7bbd47cea94bcd2d178521a2a24fce55f294c9) · [CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46987214087) · [review packet](docs/dj-06b/REVIEW_PACKET.md) |
| DJ-06C | Social authentication and secure account linking | DJ-06B | APPROVED | 2026-12-03 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/529af8818f6580309fb2898a0510115ce77effcc) · [CI passed](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47041732332) · [review packet](docs/dj-06c/REVIEW_PACKET.md) |
| DJ-06D | Central OpenID Connect provider and OAuth client management | DJ-06B, DJ-04 | APPROVED | 2026-12-03 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/e37d73e38a24151c0a6e1cb85ede5739c9c89578) · [issuer CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47153725742) · [application CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47153725765) · [review packet](docs/dj-06d/REVIEW_PACKET.md) |
| DJ-06E | MFA, passkeys and session lifecycle | DJ-06B, DJ-06D | APPROVED | 2026-12-05 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/1abb531983efaec3c65e890ee9197d58b9a2c2a2) · [MFA and recovery CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47482355375) · [review packet](docs/dj-06e/REVIEW_PACKET.md) · [approved ADR 0009](docs/adr/0009-one-way-recovery-codes.md) |
| DJ-06F | Multi-application SSO and Next.js BFF contracts | DJ-06C, DJ-06D, DJ-06E | APPROVED | 2026-12-05 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/dd13be556f26b3837e0f55f1541400e34e1eb568) · [three-client CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47538353968) · [review packet](docs/dj-06f/REVIEW_PACKET.md) |
| DJ-06G | Staff authentication and privileged access controls | DJ-06E, DJ-06F | APPROVED | 2026-12-06 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/4b5f64b730466be8e992cbe16711bbf39a3f5712) · [staff qualification CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247636) · [review packet](docs/dj-06g/REVIEW_PACKET.md) |
| DJ-06H | Account lifecycle, legacy Clerk migration and security audit | DJ-06A, DJ-06C, DJ-06E, DJ-06G, DJ-05 | APPROVED | 2026-12-06 · [human approval](#approval-and-publication) · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/3f27cf49cbc53c2b89b0a46c500bc73b54a9e4d9) · [lifecycle CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47685621255) · [review packet](docs/dj-06h/REVIEW_PACKET.md) |
| DJ-06 | Identity and authentication acceptance gate | DJ-06A, DJ-06B, DJ-06C, DJ-06D, DJ-06E, DJ-06F, DJ-06G, DJ-06H | APPROVED | 2026-12-31 · [human approval](#approval-and-publication) · base 85d53a3 · [tested candidate](https://github.com/Leydotpy/90-Nutmegs-db/commit/ffac8db2a3cea19c456ab3e5ddaa7cdfd066ccb7) · [201 tests and reviewer steps](docs/dj-06/REVIEW_PACKET.md) |
| DJ-07 | Podcast, season and episode domain | DJ-06 | APPROVED | 2026-12-31 · [human approval](#approval-and-publication) · base 4125193 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/6dbcea0cd3a2934a54f55d450d00be8382326178) · [review packet](docs/dj-07/REVIEW_PACKET.md) · [catalogue contract](docs/dj-07/CATALOGUE.md) |
| DJ-08 | Football taxonomy and sports metadata | DJ-07 | APPROVED | 2026-12-31 · [human approval](#approval-and-publication) · base 594efdc · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/3c3f822fc3aa1c71347a173001744e255ba3a326) · [review packet](docs/dj-08/REVIEW_PACKET.md) · [football contract](docs/dj-08/FOOTBALL.md) |
| DJ-09 | Media asset ownership and storage | DJ-04, DJ-06, DJ-07 | APPROVED | 2026-12-31 to 2027-01-01 · [human approval](#approval-and-publication) · base fc01c07 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/8508dad13cc9f5db4dbc6a83168e04a51c4930f4) · [review packet](docs/dj-09/REVIEW_PACKET.md) · [storage contract](docs/dj-09/STORAGE.md) |
| DJ-10 | Media processing orchestration | DJ-05, DJ-09 | APPROVED | 2027-01-01 · [human approval](#approval-and-publication) · base 6a421ec · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/4931da05f2c0e0c0297ce65f64edd3ee06c2a696) · [review packet](docs/dj-10/REVIEW_PACKET.md) · [operations](docs/dj-10/OPERATIONS.md) |
| DJ-11 | Creator accounts, networks and publishing | DJ-06, DJ-07, DJ-08, DJ-09 | APPROVED | 2027-01-01 · [human approval](#approval-and-publication) · base 623eeb0 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/8e42ae4db97a47e024c8abf918e735f3c80b509e) · [review packet](docs/dj-11/REVIEW_PACKET.md) · [Studio contract](docs/dj-11/STUDIO.md) |
| DJ-12 | Plans, memberships, subscriptions and entitlements | DJ-06, DJ-07, DJ-11 | APPROVED | 2027-01-01 · [human approval](#approval-and-publication) · base ddce52a · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/6e378409f4dc788ab5775f8f129ead8f2f00f8b0) · [review packet](docs/dj-12/REVIEW_PACKET.md) · [access contract](docs/dj-12/ACCESS.md) |
| DJ-13 | Billing and payment integration | DJ-05, DJ-12 | BLOCKED | 2027-01-01 · base 02cc393 · [local implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/90b7bbb52e5428f8b9b3e0e5936c40cefe400837) · [review packet](docs/dj-13/REVIEW_PACKET.md) · [approved ADR 0010](docs/adr/0010-flutterwave-evaluation.md) · [local work accepted](#approval-and-publication) · [incomplete sandbox inputs](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202345174) |
| DJ-14 | Playback progress and listening sessions | DJ-06, DJ-07, DJ-12 | APPROVED | 2027-01-01 · [human approval](#approval-and-publication) · base 096b25e · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/d378621375d232d11bdf16bf5525116382236e21) · [review packet](docs/dj-14/REVIEW_PACKET.md) · [playback contract](docs/dj-14/PLAYBACK.md) |
| DJ-15 | Queues, library and listening intent | DJ-14 | APPROVED | 2027-01-02 · [human approval](#approval-and-publication) · base 4fd9976 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/6fdea52ba911763723b4f3578342bb66b421b1e3) · [review packet](docs/dj-15/REVIEW_PACKET.md) · [Listener guide](docs/dj-15/LIBRARY.md) |
| DJ-16 | Transcripts, chapters and accessibility | DJ-10, DJ-12 | READY_FOR_REVIEW | 2027-01-02 · base 249f5d3 · [implementation](https://github.com/Leydotpy/90-Nutmegs-db/commit/fa7cfc4452f32200beb0823efef6f6cdddd94a8a) · [review packet](docs/dj-16/REVIEW_PACKET.md) · [text contract](docs/dj-16/TRANSCRIPTS.md) |
| DJ-17 | Community and moderation | DJ-05, DJ-06, DJ-07, DJ-08, DJ-12 | READY | 2027-01-01 · prerequisites approved |
| DJ-18 | Discovery, search and recommendations | DJ-04, DJ-05, DJ-08, DJ-12, DJ-15, DJ-16 | NOT_STARTED | — |
| DJ-19 | Analytics and reporting foundation | DJ-05, DJ-07, DJ-12, DJ-14 | READY | 2027-01-01 · prerequisites approved |
| DJ-20 | RSS, OPML and podcast interoperability | DJ-07, DJ-09, DJ-12, DJ-15 | READY | 2027-01-02 · prerequisites approved |
| DJ-21 | Live broadcasting integration | DJ-04, DJ-05, DJ-07, DJ-09, DJ-10, DJ-11, DJ-12 | READY | 2027-01-01 · prerequisites approved |
| DJ-22A | Advanced player, downloads and devices | DJ-14, DJ-15, DJ-09, DJ-12 | READY | 2027-01-02 · prerequisites approved |
| DJ-22B | Clips, quote cards and video podcasts | DJ-10, DJ-12, DJ-16 | NOT_STARTED | — |
| DJ-22C | Football intelligence and semantic search | DJ-08, DJ-16, DJ-18 | NOT_STARTED | — |
| DJ-22D | Personalisation, notifications and highlights | DJ-15, DJ-18, DJ-19 | NOT_STARTED | — |
| DJ-22E | Advanced creator analytics, recap and achievements | DJ-11, DJ-12, DJ-19 | NOT_STARTED | — |
| DJ-22F | Matchday experiences and creator AI | DJ-16, DJ-17, DJ-21, DJ-22C | NOT_STARTED | — |
| DJ-22 | Advanced feature completion gate | DJ-22A, DJ-22B, DJ-22C, DJ-22D, DJ-22E, DJ-22F, DJ-20 | NOT_STARTED | — |
| DJ-23 | Legacy data migration and compatibility | DJ-22, DJ-13, DJ-19 | NOT_STARTED | — |
| DJ-24 | Real external service integration | DJ-22, DJ-23 | NOT_STARTED | — |
| DJ-25 | Security, performance, operations and deployment | DJ-22, DJ-03, DJ-05 | NOT_STARTED | — |
| DJ-26 | Production readiness, cutover and legacy retirement | DJ-23, DJ-24, DJ-25 | NOT_STARTED | — |

## Current concern

DJ-00 ran on 26 November 2026 against the approved historical reference `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. The reviewer completed review and instructed the programme to proceed. DJ-01 was the only newly eligible concern and started from `140dcbd745e0b14d390923eccebebb32fba35466` on 26 November 2026. It moved from READY through IN_PROGRESS to READY_FOR_REVIEW on the rewrite branch, `rewrite/django-greenfield`. The five proposed decisions cover runtime and isolation, identity and tenancy, HTTP compatibility, data lifecycle, and media and async jobs. The model has 25 acyclic contexts, 136 singly owned concepts and 41 verified ER relationships. The reviewer instructed the programme to move on. DJ-02 was the sole newly eligible concern. It started on 27 November 2026 with a clean worktree at `e8fba5d644205eada00e9331df3b5f9682ba6aea`.

DJ-02 passed the clean-checkout suite with 16 tests and the hosted PostgreSQL and image checks. Its greenfield project, initial identity migration and local test guide are published. Following the reviewer's instruction, DJ-03 was the sole eligible concern and started from a clean worktree at `f6f9b3a8d7de798aec55dffbf07dc680fa3d8b89`.

DJ-03 passed 26 tests on a clean checkout plus real TLS, role isolation, concurrency and shutdown checks. GitHub Actions passed both image builds and the outage/recovery smoke test. Approval of DJ-03 made DJ-04 and DJ-06A eligible. DJ-04 started first in programme order from a clean checkout at `655f6727769fa8752a3bacda0d5ad273f6660d62`.

DJ-04 passed 46 tests on a clean checkout and the hosted PostgreSQL and runtime image checks. Its wire schema, examples and fail-closed wiring are available for review. DJ-06A remains READY. Following human approval of DJ-04, DJ-05 started first in programme order from clean commit `06ec0675973a010d124a12ca21308d15d8051555`.

DJ-05 reached READY_FOR_REVIEW on 1 December. All 60 tests passed locally and on GitHub. A real broker outage, duplicate publication and consumer restart produced one committed subscriber effect. Both event migrations reversed and reapplied on a disposable PostgreSQL database. GitHub built all three runtime images and passed the recovery checks. DJ-06A still meets its own prerequisites. [Verification and rollback](docs/dj-05/REVIEW_PACKET.md)

DJ-06A reached READY_FOR_REVIEW on 2 December. Upgrading a database created by the DJ-02 implementation preserved the seeded identities, password hashes, eligibility and Django relationships. The installed allauth subject hooks retained the user's identity after email reassignment and denied suspended accounts. All 71 tests passed locally and on GitHub. The dependency graph has no concern ready to start before the next human approval. [Verification, rollback and reviewer steps](docs/dj-06a/REVIEW_PACKET.md)

Approval of DJ-06A made DJ-06B the only eligible concern. It started on 2 December from clean commit `1bd1dd0c00cc0ba08771c5b28df699651685fd9e`.

DJ-06B reached READY_FOR_REVIEW on 2 December. All 96 tests passed on the clean checkout, including 25 account tests. GitHub Actions passed the PostgreSQL suite, image builds and outage/recovery checks. An international mailbox completed registration through a local SMTPUTF8 catcher. Provider-backed delivery remains with DJ-24. Six concerns have approval, two are ready for review and 33 await implementation. Approval of DJ-06B will make DJ-06C and DJ-06D eligible. [Reviewer steps and rollback](docs/dj-06b/REVIEW_PACKET.md)

Approval of DJ-06B made DJ-06C and DJ-06D eligible. DJ-06C started first in programme order from clean commit `0080d75225230c9f2e2e957feb29d855d3d343dc`. DJ-06D remains READY.

DJ-06C reached READY_FOR_REVIEW on 3 December. All 117 tests passed on the clean checkout, including 21 Google and Apple account tests. Concurrent claims produced one binding, and a PostgreSQL migration rollback preserved the binding and its verified owner. GitHub Actions passed the suite, all three runtime image builds and outage recovery. Provider responses were signed local fixtures. DJ-24 owns live sandbox qualification. DJ-06D is the next eligible concern. [Reviewer steps and rollback](docs/dj-06c/REVIEW_PACKET.md)

DJ-06D started on 3 December from clean commit `7ee71744318b884032b75a6e1d63ed8430f5ce78`. Its prerequisites DJ-04 and DJ-06B have human approval. After the reviewer approved DJ-06C, DJ-06D was the sole eligible concern.

DJ-06D reached BLOCKED on 3 December. The nine independent issuer protocol checks passed. With rotation enabled, one Studio renewal at minute five extended a 12-hour deadline by 300 seconds on PostgreSQL, both locally and on GitHub. The application URL configuration continues to expose the approved browser and social flows. That result prompted the replacement qualification decision in ADR 0008. At that point the dependency graph had no READY concern. [Original qualification record](https://github.com/Leydotpy/90-Nutmegs-db/blob/5d47eb17661dc3b98282f0f5b5cbe896e5797b8e/docs/dj-06d/REVIEW_PACKET.md)

The reviewer approved ADR 0008 on 3 December. DJ-06D resumed from clean commit `5d47eb17661dc3b98282f0f5b5cbe896e5797b8e` for isolated replacement qualification, beginning with the absolute grant lifetime.

DJ-06D reached READY_FOR_REVIEW on 3 December. Django OAuth Toolkit 3.4.1 held the Studio grant to 12 hours from the original sign-in across rotations and narrowed scopes. Global logout denied access and renewal for Listener and Studio in 0.460 seconds locally and 0.377 seconds on GitHub. All 16 qualification checks and 117 normal application tests passed. The issuer runs only in the qualification profile. The dependency graph has eight APPROVED concerns, two READY_FOR_REVIEW, and 31 NOT_STARTED. DJ-06E awaits DJ-06D approval. [Reviewer steps and rollback](docs/dj-06d/REVIEW_PACKET.md)

On 3 December the reviewer approved DJ-06D. With DJ-06B already approved, DJ-06E was the only newly eligible concern and started from clean commit `db1b67eceadd76ef5b417bc00ec809cacac66e45`.

DJ-06E reached BLOCKED on 4 December. Eleven isolated account, Chromium passkey and session checks passed. The required PostgreSQL storage gate failed on django-allauth 65.23.1 after first display, both locally and on GitHub. Both environments passed 117 application tests, 16 issuer tests and 11 MFA/session checks. The concurrent logout and renewal checks completed in 0.576 seconds locally and 0.592 seconds on GitHub. [MFA result](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47371696187) · [Issuer regression](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47371695855) · [Application and runtime](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47371695702)

At that checkpoint ADR 0009 proposed qualifying one-way recovery-code storage. Nine concerns had approval, DJ-05 awaited review, DJ-06E was blocked and 30 awaited prerequisites. [Original evidence](https://github.com/Leydotpy/90-Nutmegs-db/blob/040847c5894daf58bdd7c1d38350cc6236092484/docs/dj-06e/REVIEW_PACKET.md)

On 4 December the reviewer approved ADR 0009. DJ-06E resumed from clean commit `040847c5894daf58bdd7c1d38350cc6236092484` to qualify one-way recovery-code storage. DJ-06B and DJ-06D are approved. PyPI still lists 65.23.1 as the latest django-allauth release. [Approved decision](docs/adr/0009-one-way-recovery-codes.md)

On the clean checkout of `0776b66`, concurrent redemption and rotation exceeded the two-second PostgreSQL lock timeout once. The second qualification build computes hashes before taking a row lock and compares the current generation or slot value inside the transaction. Its regression test also observes the real hasher on first display, rotation and redemption. [Candidate and evidence](docs/dj-06e/REVIEW_PACKET.md)

DJ-06E reached READY_FOR_REVIEW on 5 December. The original storage gate and all nine additional recovery checks passed with the approved provider patch. All 11 other MFA/session checks, 16 issuer checks and 117 application tests passed. Three extra rounds of concurrent display, redemption and rotation passed. A stock-to-patched-to-stock rehearsal denied both retired sets after rollback and preserved the primary TOTP. The dependency graph has nine APPROVED, two READY_FOR_REVIEW and 30 NOT_STARTED concerns. Human approval of DJ-06E will make DJ-06F eligible. [Reviewer steps and rollback](docs/dj-06e/REVIEW_PACKET.md) · [Hosted results](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47482355375)

On 5 December the reviewer approved DJ-06E. DJ-06C, DJ-06D and DJ-06E have approval. DJ-06F was the sole newly eligible concern and started from clean commit `fb81d9bdb4d39645ebd7c0729592b649f7b97b86`.

DJ-06F reached READY_FOR_REVIEW on 5 December. Chromium authenticated the same staff fixture at Listener, Studio and Admin with one central login and a separate issuer MFA step for Admin. Local logout preserved Studio. Confirmed global logout denied the next protected use in 0.889 seconds on the clean checkout. All 15 BFF checks, 21 MFA/session checks, 16 issuer checks and 117 application tests passed. All three hosted workflows passed. The graph has ten APPROVED, two READY_FOR_REVIEW and 29 NOT_STARTED concerns. Human approval of DJ-06F makes DJ-06G the next eligible concern. DJ-05 still awaits its own review. [Frontend contract](contracts/bff/v1/README.md) · [Review and verification](docs/dj-06f/REVIEW_PACKET.md)

On 5 December the reviewer approved DJ-06F. Both prerequisites of DJ-06G have human approval. DJ-06G was the only newly eligible concern and started at clean commit `cebd346479cb3697cdae30493ca0564f80fa1ffb`.

DJ-06G reached READY_FOR_REVIEW on 6 December. All 17 staff qualification tests and 169 predecessor and application tests passed on a clean checkout. Two independent custodians approved a factor-bound appointment. Deprovisioning denied the next protected request in 0.232 seconds. The emergency drill enforced a 15-minute responder appointment and the rollback rehearsal preserved audit evidence. All three GitHub workflows passed. DJ-05 and DJ-06G each await human approval, and no other concern is READY. [Reviewer steps and rollback](docs/dj-06g/REVIEW_PACKET.md) · [Staff access contract](contracts/staff/v1/README.md)

On 6 December the reviewer approved all completed concerns, including DJ-05 and DJ-06G. DJ-06H was the only newly eligible concern and started at clean commit `3f1700123d19994a6bd8a346deed445ce7d41e89`. All five prerequisites have human approval.

DJ-06H reached READY_FOR_REVIEW on 6 December. All 199 tests and all three hosted workflows passed. Suspension denied protected access at all three reference clients in 0.931 seconds on the clean checkout. A deletion under a contact hold closed only after the hold was released and each owner supplied its receipt. The fixture-only Clerk rehearsal mapped one of six identities, quarantined five and found one orphan membership. Human approval of DJ-06H makes DJ-06, the identity acceptance gate, the sole eligible concern. [Reviewer steps, results and rollback](docs/dj-06h/REVIEW_PACKET.md)

On 31 December 2026 the reviewer authorized the next eligible task and approved the pending amendment. The published rewrite branch advanced from `78d23be` to the reviewed documentation commit `85d53a37a3251be450534f78f208e1d29a7eaee5`. All eight DJ-06 prerequisites have human approval. DJ-06 alone became active at that revision for integrated identity acceptance under GF-A1. [Approved ecosystem amendment](docs/ecosystem-amendments/2026-12-06/README.md)

DJ-06 reached READY_FOR_REVIEW on 31 December 2026. The 201 tests passed across the application, issuer and MFA workflows. The new tests isolate a bearer subject from an unrelated browser session and verify global logout with active Listener, Studio and privileged Admin grants. All three denied access and renewal within 1.030 seconds of confirmation in the local harness. No issuer or factor activation, deployment or legacy import took place. Human approval of this gate makes DJ-07 the sole eligible concern.

On 31 December 2026 the reviewer approved DJ-06. DJ-07 was the sole newly eligible concern and started at `412519312b81c5602203b737a5c4d9a4448e8443`. Content owns podcast, season and episode revisions, rights and release scheduling. GF-A4 leaves live recording, tenant stewardship and entitlement decisions with their respective owners.

DJ-07 reached READY_FOR_REVIEW on 31 December 2026. The PostgreSQL catalogue enforces show and season ownership, explicit release windows, reviewed platform publishing and revision-checked scheduling. All 220 tests passed across the application, issuer and staff workflows, including 18 catalogue tests and the integrated editorial permission test. Approval makes DJ-08 and DJ-09 eligible. Neither concern has started.

On 31 December 2026 the reviewer approved DJ-07, making DJ-08 and DJ-09 eligible. DJ-08 alone started on `594efdc0ca9179450e2d865b655d0222e9b71281`. The football scope of GF-A2 covers canonical identities, provider observations, corrections and typed catalogue links. DJ-09 remains READY.

DJ-08 reached READY_FOR_REVIEW on 31 December 2026. Football owns accepted provider facts, aliases, squad history and independently authorized catalogue links. All 244 tests passed across the application, issuer and staff suites, including 23 football domain cases and a live local staff curation check. The synthetic feed covers duplicates, corrections, withdrawal and timeout recovery. DJ-09 remains the sole READY concern and has not started.

On 31 December 2026 the reviewer approved DJ-08. DJ-09 was the only READY concern, with DJ-04, DJ-06 and DJ-07 approved. DJ-09 started on `fc01c0756adecb30ddfdab8fc4dbdfcc1d299e4a` for scoped storage, verified asset registration and the GF-A2 media boundary. Protected delivery stays disabled pending DJ-12 and qualification.

DJ-09 reached READY_FOR_REVIEW on 1 January 2027. Django owns scoped asset revisions, upload reservations, verified registration, presentation selection and staged removal. The Git-pinned pycflare profile passed local SDK tests. All 270 application, issuer and staff tests passed, including 25 media cases and the live local authority check. No further concern is READY. Human approval of DJ-09 would unlock DJ-10 and DJ-11. Neither has started.

On 1 January 2027 human approval of DJ-09 made DJ-10 and DJ-11 eligible. DJ-10 started on `6a421ecf3de4382dcac44dd344050b127ca7759a` with DJ-05 and DJ-09 approved. The scope is durable job orchestration and verified result application under GF-A3. DJ-11 remains READY.

DJ-10 reached READY_FOR_REVIEW on 1 January 2027. Django owns processing plans, ordered dependencies, leased attempts and application of authenticated results to verified private derivatives. All 303 application, issuer and staff tests passed, including 33 processing cases. The tests used local worker and storage doubles. DJ-11 remains the sole READY concern and has not started.

On 1 January 2027 the reviewer approved DJ-10. DJ-11 was the sole READY concern with DJ-06, DJ-07, DJ-08 and DJ-09 approved. DJ-11 started on `623eeb00ce55fb14841a44e133b2c2b5a37b24cd` for creator organizations, teams, stewardship and editorial publishing under GF-A4.

DJ-11 reached READY_FOR_REVIEW on 1 January 2027. The Studio application contract, team roles, show transfers, editorial approvals and scheduling passed 336 application, issuer and staff tests, including 33 creator tests. The application suite reached 87% statement coverage. No concern is READY. Human approval of DJ-11 would make DJ-12 the sole eligible concern. DJ-12 has not started.

On 1 January 2027 the reviewer approved DJ-11. DJ-12 was the sole READY concern with DJ-06, DJ-07 and DJ-11 approved. DJ-12 started on `ddce52ad5129209d37507d7d7184c93353716d5f` for commercial plans, subscription periods, scoped entitlements, action-specific access and protected delivery under GF-A4.

DJ-12 reached READY_FOR_REVIEW on 1 January 2027. All 375 application, issuer and staff tests passed, including 39 commerce, policy and delivery cases. The application suite reached 88% statement coverage. No concern is READY. Human approval of DJ-12 would make DJ-13, DJ-14, DJ-16, DJ-17 and DJ-21 eligible. None has started.

On 1 January 2027 the reviewer approved DJ-12. DJ-13, DJ-14, DJ-16, DJ-17 and DJ-21 became eligible. DJ-13 alone started at `02cc39314586f7c9a627bfb54eabac2faf115813` with DJ-05 and DJ-12 approved. Its scope is hosted checkout, authenticated payment events and merchant-scoped reconciliation under GF-A4.

DJ-13 reached BLOCKED on 1 January 2027. The local implementation passed 324 application tests, 17 issuer checks, 61 MFA and staff checks and four isolated Flutterwave SDK tests. The reviewer requested evaluation of Flutterwave v4 using the existing SDK. [Local ADR 0010](docs/adr/0010-flutterwave-evaluation.md) remains proposed. The payment owner must confirm the hosted flow, provide a protected sandbox and qualify real merchant-bound callbacks, readback and reconciliation. No runtime payment adapter is enabled. [Review packet](docs/dj-13/REVIEW_PACKET.md) · [Sandbox procedure](docs/dj-13/BILLING.md#real-sandbox-handoff)

DJ-14, DJ-16, DJ-17 and DJ-21 remain READY and unstarted. DJ-23 still requires DJ-13 approval. Real integration and release checks remain mandatory.

On 1 January 2027 the reviewer accepted the published local DJ-13 work and requested the next task. The external sandbox and provider selection remain open. DJ-14 started at `096b25e5076f6eea970cd296396a4ed549f609c1` with DJ-06, DJ-07 and DJ-12 approved. Only DJ-14 is active. DJ-16, DJ-17 and DJ-21 remain READY.

During DJ-14 on 1 January 2027 the reviewer approved [ADR 0010](docs/adr/0010-flutterwave-evaluation.md) and authorized real Flutterwave sandbox qualification. No further permission is required to run that check. The [sandbox procedure](docs/dj-13/BILLING.md#real-sandbox-handoff) requires an accessible test merchant, a known test charge and actual reconciliation evidence. DJ-13 remains BLOCKED on that evidence. The original review packet preserves the state at the earlier checkpoint.

The [authorized charge comparison](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202345174) passed four SDK fixture tests and then stopped at the six-input preflight. The payment owner needs to supply the [sandbox bindings](docs/dj-13/BILLING.md#real-sandbox-handoff) through the protected runner. No external charge lookup or reconciliation took place. Retry the check with the sandbox bindings and retain the full provider lifecycle gate.

DJ-14 reached READY_FOR_REVIEW on 1 January 2027. All 351 application tests and 78 issuer, MFA, BFF and staff tests passed. The 27 playback tests covered concurrent devices, stale and repeated writes, expiry, bounded progress, private continuation, guest ownership, programme discontinuities and the isolated OpenAPI profile. The public API and production identity wiring remain unchanged. [Review and verification](docs/dj-14/REVIEW_PACKET.md)

DJ-16, DJ-17 and DJ-21 remain READY. Approval of DJ-14 would also make DJ-15 and DJ-19 eligible. No subsequent concern has started.

DJ-14 was approved on 1 January 2027. DJ-15 reached READY_FOR_REVIEW from the approved DJ-14 checkpoint. The [application checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53207866618) passed 376 tests, including 25 library domain and API cases. The [issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53205452262) and [MFA, BFF and staff checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53206011942) passed 79 cases including the DJ-06F guest handoff. [Review packet and verification](docs/dj-15/REVIEW_PACKET.md) · [Private library contract](docs/dj-15/LIBRARY.md)

DJ-16 is next in tracker order. DJ-17, DJ-19 and DJ-21 are also READY. Approval of DJ-15 would make DJ-20 and DJ-22A eligible. DJ-13 still requires real merchant evidence before DJ-23. No subsequent concern has started.

DJ-15 was approved on 2 January 2027. DJ-16 reached READY_FOR_REVIEW with versioned transcripts, chapters, translations, summaries, protected captions and human approval of verified results. The [application and image checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258934368) passed 402 tests, including 25 transcript, API and migration cases. The [issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258934363) and [MFA, BFF and staff checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53258934433) passed 79 cases at the tested source. Speech, AI and storage integrations used test fixtures. DJ-24 still requires real worker, storage and client evidence. [Review and verification](docs/dj-16/REVIEW_PACKET.md) · [Publication and access guide](docs/dj-16/TRANSCRIPTS.md)

DJ-17 is next in tracker order. DJ-19, DJ-20, DJ-21 and DJ-22A are also READY. Approval of DJ-16 would make DJ-18 and DJ-22B eligible. DJ-13 still requires real Flutterwave sandbox evidence. No later concern has started.

## Approval and publication

- 2027-01-02 · The reviewer approved [DJ-15](https://github.com/Leydotpy/90-Nutmegs-db/commit/249f5d34bfe3fce5385955c15c5d364c1fca4998) and requested the next concern (“okay, i approve DJ-15. hence, begin the next task.”). DJ-20 and DJ-22A became eligible. DJ-16 starts first in tracker order with DJ-10 and DJ-12 approved.

- 2027-01-01 · The reviewer approved [DJ-14](https://github.com/Leydotpy/90-Nutmegs-db/commit/4fd99763fa9ea29063a52a6ebed0cbe006043483) and requested the next task (“okay, i approve DJ-14. hence, begin the next task.”). This makes DJ-15 and DJ-19 eligible. DJ-15 starts first in tracker order. DJ-13 needs no further authorization to run. The [sandbox retry](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202345174/attempts/2) passed four SDK tests and stopped before provider access due to incomplete environment inputs. [Qualification handoff](docs/dj-13/BILLING.md#real-sandbox-handoff).

- On 1 January 2027 the reviewer wrote “i give approval to the ADR 0010 and real flutterwave sandbox qualification so that DJ-13 will not remain blocked”. This authorizes the sandbox exercise and leaves live production payments disabled.

- On 1 January 2027 the reviewer said “i approve the just concluded task. can we move on to the next task” at [the DJ-13 checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/096b25e5076f6eea970cd296396a4ed549f609c1). This records acceptance of the delivered implementation and SDK evaluation. The required real merchant reconciliation remains outstanding, so DJ-13 stays BLOCKED pending that evidence. No live provider or release was authorized.

- On 1 January 2027 the reviewer approved DJ-12 at [the reviewed checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/02cc39314586f7c9a627bfb54eabac2faf115813) with “i approve the just concluded task. can we move on to the next task”. External integration and release gates remain mandatory.

- On 1 January 2027 the reviewer approved DJ-11 at [the reviewed checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/ddce52ad5129209d37507d7d7184c93353716d5f) with “i approve the just concluded task. can we move on to the next task”. Real Studio and provider qualification remains mandatory.

- On 1 January 2027 the reviewer approved DJ-10 at [the reviewed checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/623eeb00ce55fb14841a44e133b2c2b5a37b24cd) with “i approve the just concluded task. can we move on to the next task”. Real processor and storage qualification remains mandatory.

- On 1 January 2027 the reviewer approved DJ-09 at [the reviewed checkpoint](https://github.com/Leydotpy/90-Nutmegs-db/commit/6a421ecf3de4382dcac44dd344050b127ca7759a) with “i approve the just concluded task. can we move on to the next task”. The approval covers the local storage boundary. Real provider qualification remains mandatory.

- 2026-12-31 · DJ-08 · The reviewer wrote “i approve the just concluded task. can we move on to the next task” after the [published football review](https://github.com/Leydotpy/90-Nutmegs-db/commit/fc01c0756adecb30ddfdab8fc4dbdfcc1d299e4a). Approval covers the DJ-08 implementation and local evidence.

- 2026-12-31 · DJ-07 · The reviewer wrote “i approve the just concluded task. can we move on to the next task” following the [published catalogue review](https://github.com/Leydotpy/90-Nutmegs-db/commit/594efdc0ca9179450e2d865b655d0222e9b71281). This accepts the DJ-07 service and qualification evidence.

- 2026-12-31 · DJ-06 · The reviewer wrote “i approve the just concluded task. can we move on to the next task” after [the published identity gate](https://github.com/Leydotpy/90-Nutmegs-db/commit/412519312b81c5602203b737a5c4d9a4448e8443). Approval covers integrated qualification. Activation and external service gates remain separate.

- 2026-11-26 · DJ-00 · Human reviewer, in this chat: “i have done the review. lets move on.” Recorded as approval of the submitted baseline for the next concern. Historical master checksum provenance remains as documented.
- 2026-11-27 · DJ-01 · Human reviewer, in this chat: “lets move on to the next task”. Recorded as acceptance of the published design and ADRs 0001–0005 for DJ-02. The decision authorizes project initialization.
- 2026-11-27 · DJ-02 · Human reviewer, in this chat: “lets continue to the next task”. Recorded as acceptance of the published DJ-02 handoff for DJ-03.
- 2026-11-28 · DJ-03 · Human reviewer in this chat explicitly approved the published runtime foundation: “yes, i approve of it. continue to the next task”.
- 2026-11-30 · DJ-04 · The human reviewer approved the published service contracts and directed the next concern. “continue to the next task. i have given my approval for the previously completed task”.
- 2026-12-02 · DJ-06A · The reviewer answered “yes lets continue” to the handoff naming approval of DJ-06A as the prerequisite for DJ-06B.
- 2026-12-02 · DJ-06B · The reviewer approved the published browser accounts handoff and instructed the programme to proceed. “yes, i approva. lets continue with the next task”.
- 2026-12-03 · DJ-06C · The reviewer approved the published social authentication and account linking work and directed the next concern. “yes, i approve of the latest task. lets start work on the next task”.
- 2026-12-03 · DJ-06D · The reviewer approved the published central issuer qualification and directed the next task. “yes, the just concluded task is hereby approved. lets proceed to the next task”.
- 2026-12-05 · DJ-06E · The reviewer approved the published MFA, session and recovery qualification and directed the next task. “i approve of the just concluded task. now lets move on”.
- 2026-12-05 · DJ-06F · The reviewer approved the published three-client qualification and requested the next task. “yes, dj-06f is hereby approved. lets move on”.
- 2026-12-06 · DJ-05 and DJ-06G · The reviewer approved both outstanding review packets and requested the next concern. “i approve all the completed tasks. so lets start the next one”.
- 2026-12-06 · DJ-06H · The reviewer wrote “i approve the dj-06h task” and asked to pause the programme before DJ-06.
- 2026-12-31 · Greenfield ecosystem amendment v2.0 · The reviewer authorized approval of the pending work and directed the next eligible concern. The approved documentation preserves EC-ADR-10 through EC-ADR-19 as separate proposals. [Amendment review](https://github.com/Leydotpy/90-Nutmegs-db/commit/85d53a37a3251be450534f78f208e1d29a7eaee5)
- 2026-12-04 · ADR 0009 · The reviewer wrote “yes,i hereby approve the ADR 0009. lets move on with the task.” Approval covers qualifying the recovery provider within DJ-06E.
- 2026-12-03 · ADR 0008 · The reviewer wrote “okay i approve the ADR 0008. lets move on with the task.” This authorizes isolated Django OAuth Toolkit qualification within DJ-06D.
- The reviewer requested a GitHub commit for each completed concern before reporting. Publish the validated scope on the rewrite branch and stop after reporting until the reviewer orders the next concern. Publication and human approval are recorded separately.
- On 1 December the reviewer directed DJ-06A to start and requested a list of completed and pending tasks in every subsequent handoff. DJ-06A starts at `4ad8ddb25d268a7d1c2a85b264753f56ae621d50` with independently approved prerequisites.

## Evidence
- DJ-12 · [Review packet and reviewer steps](docs/dj-12/REVIEW_PACKET.md) · [Commercial access and delivery](docs/dj-12/ACCESS.md) · [Application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53165730951) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53139281176) · [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53139281139)

- DJ-11 · [Review packet and reviewer steps](docs/dj-11/REVIEW_PACKET.md) · [Studio contract and permission matrix](docs/dj-11/STUDIO.md) · [Final application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130573560) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130093654) · [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53130093676)

- DJ-10 · [Review packet and reviewer steps](docs/dj-10/REVIEW_PACKET.md) · [Processing and recovery](docs/dj-10/OPERATIONS.md) · [Focused processing and regression](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53102004739) · [Final application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53102210437) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101623281) · [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53101623317)

- DJ-09 · [Review packet and reviewer steps](docs/dj-09/REVIEW_PACKET.md) · [Storage, capability gaps and retention](docs/dj-09/STORAGE.md) · [Application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53097565415) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53056677084) · [Staff and media permissions](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53056677038)

- DJ-08 · [Review packet and reviewer steps](docs/dj-08/REVIEW_PACKET.md) · [Authority, selectors and migration map](docs/dj-08/FOOTBALL.md) · [Application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53053554770) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53052577686) · [Staff and football curation](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53053172876)

- DJ-07 · [Review packet and reviewer steps](docs/dj-07/REVIEW_PACKET.md) · [Contract, query budgets and migration map](docs/dj-07/CATALOGUE.md) · [Application and images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53044553362) · [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53009086506) · [Staff and scheduler](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53009086538)

- DJ-06 · [SF-05 crosswalk and reviewer steps](docs/dj-06/REVIEW_PACKET.md) · [Django and runtime images](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53004220371) · [issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53003768120) · [MFA, recovery, SSO, staff and lifecycle](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53003767803)

- DJ-06H · [Review packet and reproduction steps](docs/dj-06h/REVIEW_PACKET.md) · [Lifecycle, erasure and rollback](docs/dj-06h/LIFECYCLE.md) · [Legacy reconciliation](docs/dj-06h/LEGACY_RECONCILIATION.md) · [Hosted lifecycle checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47685621255)

- DJ-06G · [Review packet and reviewer steps](docs/dj-06g/REVIEW_PACKET.md) · [Staff contract and emergency procedure](contracts/staff/v1/README.md) · [Hosted staff, SSO and recovery](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247636) · [Hosted issuer checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247632) · [Hosted application and runtime](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47612247653)

- DJ-06F · [Review and verification](docs/dj-06f/REVIEW_PACKET.md) · [Frontend integration](contracts/bff/v1/README.md) · [Hosted qualification](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47538353968)
- DJ-06E · [Qualification and reviewer steps](docs/dj-06e/REVIEW_PACKET.md) · [Approved ADR 0009](docs/adr/0009-one-way-recovery-codes.md) · [MFA and recovery CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47482355375) · [Issuer CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47482451653) · [Application and runtime CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47482355422)

- DJ-06D · [Replacement qualification and reviewer steps](docs/dj-06d/REVIEW_PACKET.md) · [Approved ADR 0008](docs/adr/0008-central-issuer-qualification.md) · [Hosted issuer checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47153725742) · [Application checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47153725765) · [Original blocked candidate](https://github.com/Leydotpy/90-Nutmegs-db/blob/5d47eb17661dc3b98282f0f5b5cbe896e5797b8e/docs/dj-06d/REVIEW_PACKET.md)
- DJ-06C · [Review packet and reviewer steps](docs/dj-06c/REVIEW_PACKET.md) · [Upstream identity decision](docs/adr/0007-upstream-social-identity.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/47041732332)
- DJ-06B · [Review packet and reviewer steps](docs/dj-06b/REVIEW_PACKET.md) · [Browser account decision](docs/adr/0006-browser-account-proofs.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46987214087)

- DJ-06A · [Review packet and reviewer steps](docs/dj-06a/REVIEW_PACKET.md) · [Identity architecture](docs/IDENTITY_ARCHITECTURE.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46848255930)
- DJ-05 · [Review packet and reviewer steps](docs/dj-05/REVIEW_PACKET.md) · [Event operations and replay](docs/dj-05/OPERATIONS.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46619204683)
- DJ-04 · [Review packet and reviewer steps](docs/dj-04/REVIEW_PACKET.md) · [Service contracts and compatibility](contracts/v1/README.md) · [Provider inventory](contracts/v1/PROVIDERS.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46228432312)
- DJ-03 · [Review evidence and rollback](docs/dj-03/REVIEW_PACKET.md) · [Runtime operator guide](src/RUNTIME.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46171319262)
- DJ-02 · [Review packet, checks and rollback](docs/dj-02/REVIEW_PACKET.md) · [Run locally](src/README.md) · [Hosted CI](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46035332882)
- DJ-01 · [Review packet and commands](docs/dj-01/REVIEW_PACKET.md) · [Architecture and ADR index](docs/ARCHITECTURE.md) · [Domain ownership and diagrams](docs/dj-01/DOMAIN_MODEL.md)
- DJ-00 · [Review packet, acceptance criteria and reproduction](docs/dj-00/REVIEW_PACKET.md)
- [Pinned refs, baseline, defects, source provenance and branch layout](docs/dj-00/AUDIT.md)
- [All 46 SF concerns and full-master reconciliation](docs/dj-00/REQUIREMENTS.md)
- [Route, data, domain and identity crosswalk](docs/dj-00/DOMAIN-MATRIX.md)
- [Dependency risks and gates by owner](docs/dj-00/RISKS.md)

## Risks, blockers and scope decisions for review
DJ-12 verifies the GF-A4 policy and the DJ-04 storage intent using local grant, device, programme, sponsor and signing fixtures. Review currency coverage, direct upgrade links, grace and the treatment of transfers. Billing verification belongs to DJ-13. Public commerce routes and production signing remain closed. DJ-24 must demonstrate real audience, device, media, expiry and revocation enforcement. DJ-25 retains load, privacy, retention and restore drills. DJ-26 controls release. No supplementary ADR was ratified.

DJ-11 verifies GF-A4 against local grant and storage fixtures. Public Studio routes remain disabled. Review the protected owner model, two-owner transfers, 48-hour invitations, rights attestation and scheduled delegation. DJ-12 owns commercial policy. DJ-24 must qualify actual Studio scopes, factor evidence, BFF and provider flows. DJ-25 owns privacy, retention, load and recovery drills. DJ-26 retains release control. No proposed ecosystem ADR was ratified.

DJ-10 verifies the GF-A3 application boundary using the DJ-04/05 contracts and DJ-09 storage evidence. Production processing stays disabled. DJ-24 must qualify real processor builds, authenticated Broka routes, the secure output handoff, independent attestation and cleanup. DJ-25 owns capacity measurements, alarms and recovery drills. DJ-26 retains release control. The development limits and private single-output profiles are recorded for review. No supplementary ADR was ratified.


DJ-09 verifies the GF-A2 Django boundary with synthetic provider I/O. Production storage and protected signing are disabled. A presigned R2 PUT cannot by itself guarantee size or immutable storage, and an ETag cannot establish SHA-256. DJ-10 owns processing handoff, DJ-11 tenant stewardship and DJ-12 entitlements. DJ-24 must verify enforced limits, independent byte evidence, managed upload expiry and resume, private delivery and confirmed deletion against real providers. DJ-25/26 retain operational, restore and release gates. EC-ADR-15 is pending.

DJ-08 uses local v1 representations and durable repair intents. No product HTTP route, external feed or football transport is active. Actual feed identity, ordering, licensing, retention and any DJ-04/05 contract extension need verification before use. DJ-09 owns media-specific GF-A2 work, DJ-22C enrichment, DJ-23 historical mapping and DJ-24 through DJ-26 real integration, operational and release gates.

DJ-07 supplies internal v1 projections. Product HTTP activation, permanent scheduling and distribution remain closed. Registry v1 has no publication event, so committed visibility intents stay local pending a reviewed DJ-04/05 binding. DJ-08 owns football links, DJ-09 artwork, DJ-11 organization stewardship, DJ-12 commercial authorization and paid metadata policy, DJ-15 follow counts, DJ-21 verified recording handoff and DJ-23 legacy aliases and client reconciliation. See [the compatibility decisions](docs/dj-07/CATALOGUE.md).

DJ-06 resolved seven Django advisories by updating the web and worker Django pins to 5.2.20 and the isolated transport lock to 6.1.4. The following DJ-05 versions describe its original qualification. The identity issuer, recovery provider and staff profile still require separate activation decisions. DJ-23 owns real migration rehearsal, DJ-24 the actual providers and BFFs, DJ-25 operational evidence and DJ-26 cutover.

DJ-05 verified the published Broka 0.0.2 Redis Streams engine in an isolated interpreter with Django 6.1.3. The Django 5.2.19 application uses a stream reader that acknowledges after the subscriber commits. DJ-06H owns the identity lifecycle producer. DJ-09/10/21 own storage, processor and live bindings. Managed broker failover and external service integration remain with DJ-24, and production capacity and restore drills with DJ-25. [Transport qualification](docs/dj-05/REVIEW_PACKET.md) · [Pinned upstream evidence](contracts/v1/PROVIDERS.md)

The repository master hash differs from the historical checksum sidecar. All four retrieved refs carry the same Git bytes. The reviewed packet pins the Git bytes for design. Reconcile any authenticated original if it becomes available. Deployed client inventory, production data and any additional unpublished checkpoint remain unverified. These limit migration and cutover claims. The risk register assigns each open item to a DJ owner. DJ-01 dependency qualification covers a disposable installation and real PostgreSQL constraints. OIDC token/resource binding, upstream providers, BFF integrations and cutover retain their later gates. The reviewer accepted the DJ-01 design as the basis for DJ-02.

## Migration, operations and identity

DJ-00 used synthetic rows and an isolated copy of the historical application. Its 407 tests passed. The audit reproduced known API failures separately from supported behavior and compared normalized fixtures on replay. No target app, persistent migration, public API, external service or release change was made.

The 26 November 2026 pack decision selects Django Auth and django-allauth. DJ-02 owns the initial custom user, DJ-06D qualifies the single candidate issuer, and DJ-06H/23 own legacy account reconciliation. DJ-24/25/26 retain actual integration, operational and cutover gates. No target capability is certified by DJ-00.
