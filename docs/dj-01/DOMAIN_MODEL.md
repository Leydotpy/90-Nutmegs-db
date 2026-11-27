# Domain ownership and dependencies

The table is the design contract for the modular Django control plane. A concept names an aggregate, relation, policy, projection or receipt. A context can start as a module within an app. Only its owner may change the authoritative record. Readers use its public selectors or a labelled, rebuildable projection. Authentication, payment settlement, media execution and HTTP clients each have distinct trust boundaries. [Architecture overview](../ARCHITECTURE.md)

## Canonical ownership matrix

The third column lists allowed direct dependencies **from the context on the left to the owners named on the right**. These edges constrain Python imports, synchronous domain calls and cross-domain foreign keys. Delivery of an event does not introduce a reverse dependency. All contexts may import dependency-free shared types. In addition to the listed product edges, every business context may append evidence through the audit and outbox writer ports. The audit, events and offline migration ledgers are leaves. Their writers cannot invoke one another or call back into a domain. The graph check includes these common write dependencies.

| Context | Canonical concepts | Direct domain dependencies | Public responsibility |
|---|---|---|---|
| events | OutboxRecord, InboxReceipt, QuarantinedMessage, ConsumerCheckpoint | — | Publish committed intents, deduplicate deliveries and reconcile gaps by producer and aggregate. |
| audit | AuditEntry, RetentionHold, ErasureReceipt | — | Record minimal privileged-action evidence, enforce holds and account for completed erasure. Domain owners perform erasure. |
| identity | User, Profile, EmailAddress, SocialAccount, Authenticator, UserSession, OIDCClient, IssuerGrant, StaffPermission, LegacySubjectLink, ErasureRequest | — | Django Auth and allauth own account, verification, credential and issuer records. Resolve live principals, platform privileges and recovery. |
| content | Show, Season, Episode, EditorialTopic, PublicationRevision | — | Own the catalogue, issued slugs, release windows and editorial visibility. Publish a specific revision after authorization. |
| football | Region, Country, Competition, CompetitionSeason, Team, Person, SquadMembership, Fixture, MatchEvent, ProviderEntityRef, EditorialCorrection, ContentFootballLink | content | Own accepted football identity, typed links, fixture time/status, provenance and editorial overrides. |
| media | MediaAsset, AssetVersion, MediaVariant, StorageLocation, UploadIntent | content, identity | Register scoped originals and derivatives, verify bytes and issue authorized, expiring capabilities. |
| processing | ProcessingJob, ProcessingAttempt, AcceptedOutput | media | Own the job state machine, attempt leases and accepted output manifest. Delegate asset registration to media. |
| creators | Organization, TeamMembership, ShowStewardship, Network, NetworkShow, PublishingDelegation | identity, content, media | Own tenant membership, capability and show stewardship. Authorize publishing/transfer and call the content command. |
| commerce | Plan, Price, PlanBenefit, EpisodePlanRule, Subscription, EntitlementGrant, AccessDecision | identity, content, creators | Own product benefits and the one access policy. Evaluate a named action using current release, subscription, grant and scope. |
| billing | CheckoutIntent, ProviderBillingEvent, LedgerEntry, Refund | commerce, identity | Verify provider events and reconcile money. Apply commercial changes through commerce commands. |
| playback | ListeningSession, PlaybackProgress, PlaybackDevice, ActivePlaybackSession, PlaybackPreferences | identity, content, commerce | Accept versioned checkpoints, expose continue-listening and manage device handoff and player preferences. |
| library | Follow, Queue, QueueItem, Playlist, PlaylistItem, Bookmark, EpisodeInboxItem, SmartRule, DownloadIntent, GuestMergeReceipt | identity, content, football, playback, creators | Own listening intent, ordered collections and verified guest merges. A follow means interest in a subject. |
| offline | OfflinePackage, DownloadLease, DeviceRevocationReceipt | library, playback, media, commerce | Turn eligible download intent into an expiring device-bound grant. Recheck access and revoke on the device lifecycle. |
| transcripts | TranscriptRevision, TranscriptSegment, Chapter, Summary, Translation, CreatorSuggestion | content, media, processing, commerce | Accept timecoded text, provenance, approved translations and editorial suggestions. Enforce text-specific access. |
| community | Thread, Comment, Reaction, Poll, Vote, Report, ModerationAction, Appeal, Block, Mute | identity, content, football, commerce | Check target and tenant visibility and own responses, reactions and moderation history. |
| discovery | EditorialRail, Campaign, SearchDocument, RecommendationRequest, RankedCandidate, HomeProjection | content, football, creators, commerce, library, playback, transcripts | Compose bounded rails, search and recommendations. Recheck current eligible objects before disclosure. |
| analytics | AnalyticsConsent, ProductEvent, MetricAggregate, CreatorReport, ConversionAttribution, Recap, Achievement | identity, content, creators, commerce, playback | Own consented measurements, aggregates and privacy thresholds. Rebuild reports from permitted inputs. |
| feeds | Feed, ExternalFeedItem, FeedSubscription, PrivateFeedCredential, OPMLImport | identity, content, media, commerce, library | Publish eligible feeds and import subscriptions by stable feed/item IDs. Bound fetches and revoke private access. |
| live | Broadcast, LiveAdmission, OperationalProjection, RecordingLink | content, creators, media, processing, commerce | Own product schedule, role authorization and recording-to-episode workflow. Consume media-plane operational state. |
| clips | Clip, QuoteCard, ClipRender | content, media, processing, transcripts, commerce | Check source bounds and rights before accepting or serving a shareable rendition. |
| intelligence | EntityMention, CitedPassage, IndexRevision, MentionOverride | football, transcripts, discovery, commerce | Own associations between versioned transcript spans and canonical entities. Preserve corrections and filter cited results. |
| notifications | NotificationPreference, NotificationSubscription, DeliveryIntent, DeliveryReceipt, HighlightSelection | identity, library, football, discovery, analytics | Own per-channel opt-ins, deduplicated sends and ranked highlight selection. The channel provider owns actual delivery. |
| matchday | MatchdayRoom, MatchPhase, FixtureCollection | football, live, community, library, transcripts, intelligence | Bind a fixture, permitted live room, discussion, chapters and collection into one product view. |
| compatibility | PublicAlias, CompatibilityRoute | content | Resolve issued public identifiers. The HTTP composition layer calls the owning domains to translate reviewed legacy contracts. Sensitive crosswalks stay with migration/identity. |
| migration | LegacyRecordMap, ImportCheckpoint, ReconciliationIssue | — | Offline DJ-23 tooling owns restricted mappings and reconciliation evidence. An import runner composes this ledger with target owner commands. |

Concepts include library-managed records and derived values. For example, `AccessDecision` is an evaluated result and `OperationalProjection` is replaceable from an authenticated source. DB tables are introduced only by their owning concerns. The checkout, settled transaction and commercial entitlement have separate meanings and lifecycles.

## Module rules

- A dependency grants access to the owner's public command, selector or immutable type. A database FK can enforce referential integrity. The caller still uses the owner's command to mutate its record. A serializer, task, signal or admin view must pass through the same checks as a normal write.
- `src/config` wires concrete adapters. `src/api/v1` composes HTTP use cases. Cross-domain workflows live above the participating domains and can call them together in one database transaction. Subscriber routing binds handlers to contract types at the application edge. A producer imports only shared contract types and the outbox writer.
- Shared contracts contain data, schema versions and ports. Domain modules define the ports they require. Adapters implement those ports and may import their public types. The domain cannot import the adapter, legacy modules, a transport SDK or HTTP presentation code. Generic content-type traversal is disallowed for permission-sensitive targets.
- Database migrations follow the same direction as domain references. For a new cross-domain association, place the relation in the later-consuming owner. Defer its table and FK until both endpoints exist. `AUTH_USER_MODEL` is bootstrapped in DJ-02, and relationships to the custom user are swappable.
- The composition layer can consult additional owners to authorize a workflow. It must carry server-derived scope and version across the command boundary. In particular, a media capability, studio publish or admin write cannot be requested with caller-supplied proof of access.
- The migration runner is a separate entry point with read-only credentials for a legacy snapshot. Normal web, worker and scheduler roles have neither those credentials nor imports of the migration runner. Public compatibility lookups use reviewed aliases. Never query the restricted identity crosswalk from an anonymous route.

## Catalogue, football and tenant relationships

```mermaid
erDiagram
    User ||--o{ TeamMembership : joins
    Organization ||--o{ TeamMembership : grants
    Organization ||--o{ ShowStewardship : controls
    Show ||--o| ShowStewardship : has
    Show ||--o{ Season : groups
    Show ||--o{ Episode : publishes
    Season o|--o{ Episode : orders
    Show ||--o{ NetworkShow : participates
    Network ||--o{ NetworkShow : includes
    Competition ||--o{ CompetitionSeason : stages
    CompetitionSeason o|--o{ Fixture : schedules
    Team o|--o{ Fixture : hosts
    Team o|--o{ Fixture : visits
    Fixture ||--o{ MatchEvent : records
    Show o|--o{ ContentFootballLink : references
    Episode o|--o{ ContentFootballLink : references
    Team o|--o{ ContentFootballLink : tags
    Fixture o|--o{ ContentFootballLink : contextualizes
```

`Show` is the product podcast. A season belongs to exactly one show. An episode always belongs to a show and may belong to one of **that show's** seasons. Use a composite unique key on `Season(show_id, id)` and an FK from `Episode(show_id, season_id)`. Check the full constraint in PostgreSQL even for bulk/import writes. Published slugs are stable within their documented URL namespace. Maintain a deterministic redirect/alias on an approved rename. Archive hides discovery and new capability issuance.

Creators owns the current show-to-organization assignment, unique per show. Private drafts can exist before stewardship has been established. An organization-scoped show needs an active steward for studio writes or publication. DJ-07 may publish an explicitly platform-owned editorial show with a live platform publishing permission. An unassigned draft never defaults to platform ownership. Before DJ-11, keep organization-scoped publication unavailable. Network inclusion is a separate, non-owning relationship. A transfer locks the show and stewardship row, checks both parties' approved authority and records the old and new organization in the audit transaction. Network membership alone conveys neither staff rights nor paid access.

A content link has exactly one catalogue endpoint and one typed football endpoint, enforced by FK and check/uniqueness constraints. The diagram shows selected targets. Teams cover club and national sides. A person can hold time-bounded player, coach or staff roles. Friendlies can exist outside a competition season. Fixtures have distinct home and away team references, each optional until the participants are known. A competition season and podcast season have independent identities. Preserve provider-scoped IDs, revisions, kickoff in UTC and manual corrections. A source reversal supersedes an event revision and triggers projection repair.

## Publication, subscriptions and money

```mermaid
erDiagram
    Episode ||--o| EpisodePlanRule : targets
    Plan ||--o{ EpisodePlanRule : qualifies
    Plan ||--o{ Price : offers
    Plan ||--o{ PlanBenefit : includes
    User ||--o{ Subscription : holds
    Price ||--o{ Subscription : prices
    User ||--o{ EntitlementGrant : receives
    Subscription o|--o{ LedgerEntry : reconciles
    ProviderBillingEvent o|--o{ LedgerEntry : explains
    LedgerEntry ||--o{ Refund : offsets
```

Content owns release intent and windows (`published_at`, premium availability, public availability, visibility). Commerce owns the commercial association between a specific episode and a plan and direct grants with validity, scope, action and revocation. Its episode reference is unique for a single required plan. This avoids a reverse FK from content to commerce. While commerce is absent, protected actions and plan-dependent publication fail closed. Once available, the publication workflow checks the current plan rule in the transaction recording the release. Discovery and HTTP may project a required plan from commerce. Categories remain editorial.

Each effective subscription references the immutable price it bought. Commerce owns its period and status. Billing owns external transaction references, idempotent financial effects and refund/chargeback evidence. A transition to a future cancellation preserves access to period end. Successful checkout initiation alone has no entitlement effect. Amounts reconcile by ISO currency. Preserve the original ledger amount when issuing an offset. [Data lifecycle decisions](../adr/0004-data-lifecycle.md)

## Media, jobs and listening

```mermaid
erDiagram
    Show o|--o{ MediaAsset : scopes
    MediaAsset ||--o{ AssetVersion : versions
    AssetVersion ||--o{ MediaVariant : offers
    MediaVariant ||--o{ StorageLocation : resolves
    AssetVersion ||--o{ ProcessingJob : requests
    ProcessingJob ||--o{ ProcessingAttempt : leases
    ProcessingAttempt ||--o| AcceptedOutput : supplies
    AssetVersion ||--o{ TranscriptRevision : sources
    TranscriptRevision ||--o{ TranscriptSegment : contains
    Episode ||--o{ PlaybackProgress : times
    User ||--o{ PlaybackProgress : resumes
    Queue ||--o{ QueueItem : orders
    Episode ||--o{ QueueItem : identifies
```

Media scopes each asset explicitly to a show, personal owner or restricted platform use. A show-scoped asset inherits its current steward through creators at the use-case boundary. Source revisions and provider object IDs cannot substitute for the public asset ID. A job records its input revision, immutable profile and deadline. Accept a manifest at most once for the active attempt. Only media changes a variant's readiness after output verification. Players consume a capability tied to action, asset version, variant and expiry.

A user has at most one current progress row per episode. Queue identity is a user or server-issued guest owner, with unique episode membership and a deferrable unique position per queue so a transaction can reorder multiple items safely. On a verified guest handoff, keep the account queue order and append unseen guest episodes once. A paid subscription, a free follow, a progress checkpoint and a consented analytics event remain independently writable only by their named owners.

## External authorities

| Authority | Facts it owns | Django boundary |
|---|---|---|
| Listener, Studio and Admin BFFs | Separate browser sessions and server-side grant custody | Identity validates resource, client and account. Domain owners enforce current permission. |
| Payment provider | Settlement, refund and chargeback facts | Billing reconciles authenticated facts. Commerce alone writes local subscriptions and grants. |
| Cloudflare R2, Images, Stream and CDN | Stored bytes, provider operation status and delivery | Media owns asset/version identity and lifecycle; Python adapter uses qualified pycflare operations. |
| Independent media, transcript, AI and ranking services | Execution, attempt output and model/runtime evidence | Django submits versioned requests and validates scope, revisions, cost and outputs before application. |
| Media Control Plane, JRTC and Janus | Runtime rooms, pipelines, signalling and recording execution | Live owns product schedule/admission and recording links. Clients go directly to the media plane. |
| Broka and optional lightweight task transport | Transport delivery and operational offsets | Events owns durable outbox/inbox. Django owns retry limits, deduplication and reconciliation. |
| Social, email, sports and notification providers | Upstream assertions, delivery receipts or source data | Identity, football or notifications verifies and applies accepted facts under its own policy. |
