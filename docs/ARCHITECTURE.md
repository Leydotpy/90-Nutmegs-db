# Target architecture — provisional decisions for DJ-01

The product is a football-first podcast, video/audio, membership, community, live media and creator platform. Django is a new modular business control plane; independently deployable processing utilities may be Rust or Python according to benchmarks, libraries and operational needs. No universal Rust mandate. Use PostgreSQL, Django/DRF, a reproducible Python lock, Django Auth + django-allauth identity, Redis/Valkey cache, Broka adapter for integration events, optional lightweight Celery tasks, Cloudflare via pycflare. Verify supported versions and exact APIs in DJ-03/04; legacy Python 3.14+ is a reference, not a forced new dependency choice.

## Logical topology
```mermaid
flowchart TD
  L[Listener / Creator Studio / Admin] --> N[Separate Next.js BFF clients]
  N --> A[Central Django allauth OIDC issuer]
  A --> P
  N --> D[Django HTTP API and policies]
  D --> P[(PostgreSQL)]
  D --> C[(Redis / Valkey)]
  P --> O[Outbox dispatcher]
  O --> B[Broka transport adapter]
  B --> W[Independent processing services]
  W --> B
  B --> I[Django inbox and result application]
  D --> S[Storage adapter / pycflare]
  L --> S
  D --> M[Media control plane adapter]
  M --> J[Signalling / JRTC / Janus]
  L --> J
```
The graph is logical; actual protocol, deployment and package availability must be verified. Media bytes do not traverse Django except bounded metadata. Django authorises access; CDN/provider serves media. External services never read/write the Django database. Separate runtime roles for HTTP, dispatcher, consumer, scheduler and migrations as needed; avoid duplicate scheduling and unbounded connections.

## Proposed canonical ownership
| Domain | Django owns | External owner |
|---|---|---|
| Identity | canonical custom user, accounts, sessions, OIDC issuer, roles, permissions and audit | upstream Google/Apple social identity only; no external canonical user owner |
| Content | podcast, season, episode, release, taxonomy | no secondary mutable content owner |
| Football | entities, fixture links, provider mapping, editorial correction | source data provider / entity extraction |
| Creator | organisations, shows, team roles, publishing | studio UI is consumer |
| Commerce | plans/prices, subscription projection, entitlement, access policy | payment provider transaction truth |
| Media | asset references, business lifecycle, access, processing request/result | object storage/provider, processing execution |
| Transcripts | accepted versions, timecodes, chapters, summaries, language, provenance | transcription/AI execution |
| Playback/library | progress, sessions, queue, follows, playlists, downloads intent | player/device client renders and plays |
| Community | posts, polls, moderation, reactions, reports | optional moderation provider |
| Discovery | eligibility, editorial, search read model, filtered recommendations | heavy embeddings/ranking/indexing |
| Analytics | consent, events, reports, authorised aggregates | compute service when warranted |
| Broadcast | product schedule, access, published episode, operational read projection | Media Control Plane owns sessions, pipelines and recording execution |

## Suggested source layout (approve in DJ-01)
```text
src/
  manage.py
  config/settings/{base,development,test,production}.py
  config/{urls,asgi,wsgi}.py
  domains/{identity,content,football,creators,commerce,media,playback,library,community,discovery,analytics,live}/
  integrations/{identity,billing,storage,events,processing,live}/
  shared/{errors,ids,observability,clock}/
  api/v1/
  tests/
```
Each domain owns its models, migrations, services, selectors, policies, tests and public interfaces where applicable. Dependency arrows go via public domain interfaces/ports; domain code does not import provider SDKs or presentation serializers. Use normal Django apps and explicit URL registration, no bespoke app loader. Do not create empty apps purely to match the diagram. `src/` is new; legacy `app/` is reference-only until approved archival/retirement. New settings/runtime/test discovery must not import it. Use a separate target database, credentials and migration table, not the old schema. Final layout and names may change by approved ADR.

## API, persistence, and security defaults
Version public API (proposed `/api/v1/`), explicit compatibility mapping and OpenAPI snapshots. Use stable public identifiers with explicit legacy mapping; decide ID strategy before migrations. UTC storage, timezone-aware presentation; integer minor units and currency; constrained transitions, transaction locks/version fields and unique idempotency keys. Soft deletion only when justified by retention/ownership and privacy obligations. Enforce object permissions at every service boundary; serializers do not own business policy. Include guest-to-account merge and multi-device conflicts. Logs/metrics/traces must not leak secrets, private transcript content or tokens. Fail closed for protected operations; bounded degraded fallback for non-sensitive discovery. No automatic publishing of generated AI content.

## External packages and interfaces
Shared contracts, media-rs, transcription, AI toolkit, recommendation engine and JRTC/Media Control Plane are independently deliverable. Their names and exact technology are provisional. Rust packages need not exist for DJ-00–23/25 development with fakes; DJ-24/26 cannot claim real integration/release until required capabilities are tested. No raw media bytes in broker messages; use scoped asset references, authenticated transport and stable result schemas. See contract requirements.

## Native identity architecture (v1.1)
User-approved switch from Clerk to Django Auth and django-allauth. See `IDENTITY_ARCHITECTURE.md` for authority, token/security decisions and package qualification; `../contracts/IDENTITY_CLIENT_CONTRACT.md` for frontend integration. One central issuer, independent confidential BFF clients, server-side token management, live Django permission policies. No Clerk runtime or dual issuer. DJ-02 bootstraps the custom user before initial migrations; DJ-06A–H implement identity and DJ-06 gates downstream work. DJ-24 validates real social/email providers; DJ-23/26 rehearse and approve any migration/cutover.
