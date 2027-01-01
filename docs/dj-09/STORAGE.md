# DJ-09 · Media ownership and storage

[Review packet](REVIEW_PACKET.md) · [Domain ownership](../dj-01/DOMAIN_MODEL.md) · [Tenant policy](../adr/0002-identity-and-tenancy.md) · [Lifecycle](../adr/0004-data-lifecycle.md) · [Storage and jobs](../adr/0005-media-and-jobs.md) · [Service contracts](../../contracts/v1/README.md) · [GF-A2](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A2.md)

## What is available

Django owns the media identity, scope, upload policy, lifecycle and acceptance of independently verified facts. Storage owns bytes. An asset may be ready while its show or episode is still a draft. Processing, publication and entitlement each have a separate owner.

The implementation exposes internal Python commands and a transient v1 upload response. Product HTTP routes, live provider credentials, automated dispatch and protected delivery remain off. A deployment requesting the `storage` service port still fails closed. The SDK profile is available to development and qualification. No in-memory implementation or arbitrary adapter path is selectable in production.

## Identity and access

The [media binding](../../src/config/media.py) composes the DJ-07 editor with a separate direct `media.manage_media` grant. It reuses the live provider proof, current appointment, verified account, MFA and publication permission checks. No permission is granted by these migrations. For the current platform catalogue only, `PLATFORM` is a fixed server-owned namespace. The service locks the show and current grants before the selected target and asset revision. A show ID alone proves nothing. The actor, resource, target version and storage namespace must still match after external I/O.

Only explicitly platform-owned shows and their actual episodes are eligible. Organization and unassigned targets stay closed pending DJ-11 stewardship. Personal and unscoped file uploads have no entry point. A podcast season cannot own a file. A withdrawal uses the current scope and revision even after archival. No withdrawal path can sign an upload.

| Record | Durable meaning |
|---|---|
| `MediaAsset` | Public UUID, server tenant, show, optional episode, kind and access class. An optional source points to a specific verified version with the same owner. |
| `AssetVersion` | Immutable asset and monotonically allocated revision. Holds lifecycle state and a retention hold. A replacement uses a new revision and new location. |
| `StorageLocation` | Immutable application object UUID and adapter namespace. An object key is generated internally. A managed provider resource is bound once. Provider identifiers stay within the storage boundary. |
| `UploadIntent` | Actor, target revision, retry identity and fingerprint, permitted role, size, type, expected digest and half-open validity window. |
| `Registration` | One immutable verification receipt recording independent evidence ID, sealed generation, detected MIME, byte count, SHA-256 and verification time. |
| `MediaVariant` | One registered presentation per revision. Additional representations are separate assets with source lineage. Role, container, codec, dimensions, bitrate, sample rate, duration in milliseconds, language and profile remain distinct. |
| `MediaAudit`, `Notification`, `Removal` | Append-only transition evidence with correlation ID, verified callback digest and a durable deletion request with a grace deadline and confirmation. No media body, signed link or webhook secret. |

## Direct upload contract

Use [typed inputs](../../src/domains/media/ports.py), [admission](../../src/domains/media/intents.py) and [lifecycle commands](../../src/domains/media/services.py) from a trusted application composition layer. Resolve the editor from a verified `staff.action` proof and live issuer lookup. A future HTTP binding must follow ADR 0003 and reauthorize every operation with a resource-bound credential. The caller cannot supply a storage key, provider ID, actor, tenant, resolver or proof of verification.

```python
from api.v1.media import upload
from config.media import media_editor
from domains.content.services import Target
from domains.media.intents import reserve
from domains.media.models import Access, Kind, Role
from domains.media.ports import Upload
from domains.media.services import finalise, issue

editor = media_editor(proof, reload_proof)
target = Target.of(episode)
spec = Upload(Kind.AUDIO, Role.MASTER, Access.PRIVATE, "audio/mpeg", byte_count, digest)
intent = reserve(editor, target, spec, key=retry_uuid, store=storage)
transfer = issue(editor, target, intent.pk, storage)
response = upload(intent, transfer)
# The client transfers bytes directly. A subsequent authorized request inspects storage.
version = finalise(editor, target, intent.pk, storage)
```

1. `reserve` deduplicates by actor and retry UUID with a fingerprint of the full target, intent and namespace. Reuse for changed content raises `retry_conflict`. A refresh never silently extends a previous grant. A replacement must identify the current revision. Keep a new UUID for each distinct derivative.
2. `issue` claims the row before asking the adapter for a transfer. The caller passes no external endpoint. The server validates object identity, method, allowlisted HTTPS origin, expiry and intent binding. Credentials are excluded from representations, audit and durable events. The response uses `private, no-store` and `no-referrer`. A repeated successful issue does not recreate or return the bearer. Lost responses require reconciliation or expiry.
3. `finalise` performs independent inspection outside any transaction. Missing evidence leaves the object private and pending. A clean, sealed and private object must match scope, object ID, generation, upload time, detected format, expected bytes and SHA-256. The expected digest is absent from the verifier request. A foreign reference, reused evidence ID, unsafe finding or mismatch quarantines the revision. Late results cannot revive expired or withdrawn assets.
4. Only a successful transaction can make a registration and variant ready. The publication owner retains control of release. The DJ-04 `ObjectRevision` and `StorageIntent` projection preserves the canonical asset, revision, object UUID, transfer use, byte ceiling and expiry. Tenant and request ID belong to the surrounding command. No new transport or event is enabled. DJ-10 must create and deduplicate processing work through the approved DJ-05 mechanism.

These are conservative application admission limits for review. They require provider enforcement before deployment. The grant ceiling is five minutes, with at most eight active reservations and 2 GiB of outstanding claims per show. Media duration is bounded to four hours and images/video to 64 million pixels. Limit changes require policy review and measurement.

| Kind | Allowed detected MIME | Maximum | Target |
|---|---|---:|---|
| Audio | `audio/mpeg`, `audio/mp4`, `audio/wav` | 100 MiB | Private R2 |
| Image | JPEG, PNG or WebP | 8 MiB | Managed Images for artwork, private R2 for a source archive |
| Video | MP4 or WebM | 1 GiB | Stream Direct Creator Upload below 200,000,000 bytes, direct-user TUS at or above that boundary |
| Document | `text/vtt` for captions, `application/json` for waveforms | 8 MiB | Private R2 |

Never infer privilege from a file extension, codec or category. Use the selected role. `master` is never a public presentation. `rendition`, `preview` and `waveform` require a parent. A derivative may keep its parent's access class or become private. A protected parent cannot be made public through a preview tag.

## Cloudflare capability record

The [Cloudflare adapter](../../src/integrations/cloudflare.py) uses [pycflare 0.0.1 at f214c80de3](https://github.com/Leydotpy/pycflare/tree/f214c80de3843d47f0593386a60169c77e8bc801/src/pycflare). The [storage dependency group](../../src/pyproject.toml) includes `storages` and `media` from that exact Git commit. Development includes this group. [uv.lock](../../src/uv.lock) records the immutable source and resolved dependencies. The normal runtime image does not select the group. No raw REST, direct boto3 code, provider fork or second SDK is present. The application has no file-backed storage dependency.

| Product | Exercised through the pinned SDK | Unverified or unavailable before production |
|---|---|---|
| R2 | Generate a real local PUT signature for the generated path and type. Check the path and expiry. Simulate HEAD and deletion via a test transport. Build public object URLs with `R2Client.url` on a dedicated custom domain. | `presign_put` has no length or write-once argument. `head` exposes size, ETag and metadata without independent full-object SHA-256. The client does not expose a presigned multipart creator flow or a conditional generation delete. Qualify enforced limits, sealing, byte verification, private buckets, multipart/abort, range support and exact deletion before use. |
| Images | `create_direct_upload` with provider-generated ID, creator intent, expiry and signed delivery required. Provider metadata must match ID and creator, be private and complete. Named public `cover` uses `ImagesURLBuilder.delivery` with separate publication approval. | Prove provider expiry, one-use behavior, ownership echoes, completion fields, private variant protections and independent validation. Private signing remains disabled even though the SDK exposes an image signer. |
| Stream | `create_direct_upload` with limited duration and signed playback required. `create_tus_upload` for large video sets direct-user mode, byte length and creator with signed-delivery, duration and expiry metadata. Verify exact raw webhook bytes using `StreamWebhookVerifier`. | The SDK can encode TUS metadata. Its acceptance and enforcement by the provider, actual chunk resume, abandoned sessions, readiness metadata, playback, HLS manifests, keys, segments and signed download expiry need real qualification. No transcoding or playback runs here. |

The adapter requires independent `Safeguards` supplied through reviewed server wiring. `admit` must enforce the immutable ticket, size, type, quota, private origin, expiry and write-once property. `locate` must prove the existing allocation under that request. `attest` must independently establish the byte facts, generation, safe scan and detected format. `fenced` must prevent a delete from targeting a different generation. `absent` must establish absence across replicas. These are application requirements. The package does not supply these guarantees as a unit. No production implementation of those additional controls is claimed. Missing controls keep activation closed. Investigate an upstream pycflare extension first for unsupported provider operations. Any alternate provider path requires separate review under ADR 0005 and the original provider constraint.

The two-second caller deadline covers one adapter operation. A process allows four concurrent SDK calls, including unfinished calls after caller timeout. A full pool fails immediately. The underlying SDK may have a longer transport retry period. A deadline limits caller wait and does not cancel remote work. Never blindly re-POST after timeout, a rate limit, a lost reply or a server error. Retain the request ID. An unavailable read leaves state unchanged. Reconcile with bounded backoff and jitter in the qualified scheduler. SDK errors are mapped to fixed, non-sensitive errors. Maintain separate private and public credentials, scoped buckets and least privilege per environment. Rotate callback keys separately from upload and delivery credentials.

## Reconciliation, delivery and withdrawal

[Reconciliation](../../src/domains/media/lifecycle.py) handles the gap between allocation and durable acknowledgement. An expired or revoked caller never receives a grant. A stale issuing claim becomes eligible for reconciliation after 30 seconds. A verified callback needs the exact raw body, current signature, creator intent, provider UID, product and account namespace. Limit the body to 64 KiB and the signature header to 1 KiB. Retain only a digest and timestamps. Coalesce duplicate or out-of-order notifications into one pending inspection. Retry with `reconcile` using a fresh live authorization. The callback cannot publish, allocate a new revision or override an existing receipt.

[Delivery](../../src/domains/media/delivery.py) requires current DJ-07 public visibility and an explicitly public verified non-master presentation. Selection takes two queries for the tested public show artwork. It chooses newest creation time with a UUID tie-breaker. Withdrawing a registered replacement cannot revive an earlier version. Only direct derivatives of an available original or independent assets are eligible for public selection. Deeper chains require an approved ancestry policy. The separate publication lookup must approve the exact generation, variant and checksum. Return only the approved copy and recheck publication and selection after resolution. R2 development domains, storage endpoints, userinfo, query grants and mixed origins are excluded. Managed public images need a separately approved public ID. A private provider resource cannot be made public by assigning a tag.

All protected actions including preview, HLS, ranges, private artwork, streaming and download are denied pending DJ-12 and DJ-24. No entitlement can be inferred from catalogue visibility. Future issuance must enforce canonical action-specific rights and the shorter of remaining authorization and five minutes. Account for previously issued capabilities surviving revocation until expiry. Keep private origins closed. Reject direct origin access, use authenticated edge routing, TLS, restrictive CORS and origin checks, rate limits and scoped cache purges. Never share personalized responses. Version only approved public copies for immutable caching. Measure purge and revocation latency before deployment.

### Retention and deletion

A withdrawal first removes eligibility. `maintain(store)` expires up to 100 overdue intents per pass and considers up to ten due removals in that namespace. An expired, quarantined or withdrawn revision receives a durable removal request due no earlier than 24 hours after both retirement and grant expiry. Incomplete transfers also need provider-native abort and lifecycle rules. Run the bounded pass periodically only after worker and storage qualification. Nothing is scheduled against a live account here.

A hold or a remaining child version blocks removal. Release descendants first. A deletion claim can be retried after 30 seconds with the same removal ID. Fence the exact locator, generation and owner, then verify absence before confirming. Failure keeps the tombstone pending. Never infer deletion from an empty response or change a provider ID on retry. After confirmation retain audit, linkage and receipt evidence. Monitor oldest unfinished reservation, verification lag, quarantines, abandoned bytes, retries, holds, deletion lag and scoped purge failures using opaque IDs and redacted reason codes.

The table applies the [retention policy](../adr/0004-data-lifecycle.md) and identifies unimplemented external controls. Holds and any legal or billing requirements prevail over normal disposal. The editor cannot release a hold. A creator deletion must trigger a scoped ownership and rights check, withdrawal and descendant reconciliation. It must never issue an unqualified bucket-wide cascade.

| Category | Storage, visibility and tier | Retention, recovery and deletion |
|---|---|---|
| Originals, masters and archives | Private R2 standard or protected managed original. Cold tier only after owner approval. | Non-regenerable. The owner agreement controls source lifetime and any longer hold. Require verified independent backup before live use. Withdraw on authorized removal and revalidate references before cleanup. |
| Published audio, video, artwork, thumbnails and clips/previews | Separate approved public copies or private signed R2, Images or Stream. Standard or managed tier. | Keep through the approved release and rights window. Invalidate edge copies on withdrawal. Rebuild derivatives from retained verified originals and profiles. Preserve any irreplaceable edit as a source. |
| Waveforms, captions and transcripts | Private R2 by default, release per explicit policy. | Retain with source rights. Generated derivatives may be rebuilt. Back up human edits and cascade withdrawal to dependent indexes and replicas. |
| Incomplete uploads, rejected content, processing scratch and failed artifacts | Isolated private ingress or temporary worker storage. No public route or ordinary backup. | Expire unfinished grants, quarantine failures, observe the 24-hour reconciliation grace, then verify cleanup. Configure native multipart abort and temporary-prefix expiry with the same holds and grace before activation. DJ-10 owns processing intermediates. |
| Exports, recovery replicas and backups | Separate restricted, encrypted recovery or export namespace and credentials. | Purge exports at authorized expiry. DJ-25 must set bounded rotation and test recovery. Replay erasure and withdrawal evidence before reopening restored data. |

## Compatibility and migration

Use the [historical inventory](../dj-00/inventory.json) and [routes](../dj-00/routes.json) from the approved checkpoint only on a separate restore. Legacy `media.MediaAsset`, `MediaVariant` and `MediaLocation` names do not imply schema or database compatibility. Map old IDs and provider keys through a restricted crosswalk. Reconcile audio quality against role, format, bitrate, sample rate and master linkage. Resolve generic images to actual show/episode ownership and video to the same canonical episode. Convert durations to milliseconds. Hold missing ownership, uncertain checksums, ambiguous public access, unmatched files and duplicate keys for review. Never classify private material from the legacy URL alone.

Keep existing `media/audio/add/`, episode streaming and dashboard image/audio callers behind their current authorized contract until DJ-23 validates their migration. Do not reinstate legacy offline licenses or DRM. No new endpoint replaces these callers in DJ-09.

For export or storage migration, enumerate tenant, asset, revision and object UUID in restartable batches under a restricted operator. Copy outside Django using approved storage tools. Independently compare byte count, SHA-256, metadata, permissions, joins and per-scope totals. Preserve originals and the old read mapping. Prepare a separately reviewed location cutover, switch one verified cohort atomically and compare both allowed and denied reads. Retry missing copies without overwriting verified inputs. Reverse the routing change if parity fails. Current locations are immutable. DJ-23/24 must rehearse the crosswalk and switch before any live move. DJ-26 controls retirement.
