# 90nutmegs backend architecture

Django owns the product records, permissions, public API and accepted results. PostgreSQL is the system of record. Storage and CDN services move media bytes. Independent processors run media, transcription, AI and ranking jobs. The independent Django Media Control Plane owns live operational intent, placement and recording registration. Its delegated orchestrator reconciles execution, and the Rust/GStreamer runtime reports the applied scene and pipeline state. Each of the three Next.js applications has its own server-side browser session. [Ownership, media paths and decision status](ecosystem-amendments/2026-12-06/README.md)

DJ-01 specifies how those boundaries fit together. Decision status and human approval are recorded in the [implementation tracker](../IMPLEMENTATION_TRACKER.md).

```mermaid
flowchart LR
    Browser[Listener / Studio / Admin browser] --> BFF[Per-application Next.js BFF]
    Browser -->|sign in| Issuer[Central Django identity]
    BFF -->|code exchange| Issuer
    BFF -->|resource-bound access token| API[Django business API]
    Issuer --> DB[(PostgreSQL)]
    API --> DB
    API --> Cache[(Disposable cache)]
    DB --> Dispatcher[Outbox dispatcher]
    Dispatcher --> Transport[Broka adapter]
    Transport --> Worker[Independent processor]
    Worker -->|versioned result| Transport
    Transport -->|deliver event| Consumer[Inbox consumer]
    Consumer --> DB
    API -->|authorize upload or delivery| Edge[Storage and CDN]
    Browser -->|scoped byte transfer| Edge
    API -->|bounded admission or scheduling command| Plane[Django Media Control]
    Plane -->|desired production and generation| Orchestrator[Rust stream orchestrator]
    Orchestrator -->|fenced execution| Runtime[Rust and GStreamer runtime]
    Browser -->|contribution| VideoRoom[Janus VideoRoom]
    VideoRoom -->|qualified media forwarder| Runtime
    Ingest[SRS external ingest] --> Runtime
    Runtime -->|programme output| Delivery[Delivery adapter and CDN]
    Delivery -->|authorized HLS playback| Browser
    Plane -->|publish sequenced status and recording refs| Transport
```

| Design question | Record |
|---|---|
| Who owns each record, and which modules may depend on each other? | [Bounded contexts, ownership matrix and entity relationships](dj-01/DOMAIN_MODEL.md) |
| What should DJ-02 run and where should it live? | [ADR 0001 · Runtime and isolation](adr/0001-runtime-and-isolation.md) |
| What identifies a user, organization, client and privileged session? | [ADR 0002 · Identity, tenancy and threat model](adr/0002-identity-and-tenancy.md) |
| What does a client see on success, conflict, denial or migration? | [ADR 0003 · HTTP and compatibility](adr/0003-http-and-compatibility.md) |
| How are changes, money, deletion, retention and audit handled? | [ADR 0004 · Data lifecycle](adr/0004-data-lifecycle.md) |
| How do uploads, protected playback, jobs and live recording cross services? | [ADR 0005 · Media, jobs and live operations](adr/0005-media-and-jobs.md) |
| Which checks passed and what still requires qualification? | [DJ-01 review packet](dj-01/REVIEW_PACKET.md) |

The identity decision selects Django Auth and django-allauth. DJ-06D qualified Django OAuth Toolkit 3.4.1 as the single issuer in its isolated profile. DJ-06 verifies the integrated identity guarantees. DJ-24 verifies real third-party providers and BFFs, and DJ-26 owns cutover. [Identity decision](IDENTITY_ARCHITECTURE.md) · [Issuer qualification](dj-06d/REVIEW_PACKET.md) · [Client contract](../contracts/IDENTITY_CLIENT_CONTRACT.md) · [Service contracts v1](../contracts/v1/README.md)

DJ-00 pins the approved source reference and its known defects. DJ-01 designs a separate source tree and database. The first target application and its initial custom-user migration belong to DJ-02. [Historical baseline](dj-00/AUDIT.md) · [Migration strategy](MIGRATION_STRATEGY.md)
