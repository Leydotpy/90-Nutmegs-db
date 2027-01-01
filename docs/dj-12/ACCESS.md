# Commercial access and protected delivery · DJ-12

Use [AccessPolicy.evaluate](../../src/domains/commerce/policy.py) for every commercial action. The [v1 application boundary](../../src/api/v1/commerce.py) exposes a minimal decision, a private subscription page and an authorized delivery request. These functions are internal. Product HTTP routes, scope registrations and live signing remain closed. [Review evidence and reproduction](REVIEW_PACKET.md)

## Products and operators

A plan has a stable unique code independent of its display name, price, editorial categories and Django groups. Each plan belongs to a creator organization or to the platform. A bundle contains 1–100 distinct action and scope pairs. Each pair covers one show or a network. A network resolves its current shows when access is requested. A show-specific benefit binds its stewardship version. Removing a network link or transferring a show ends the old relationship. A direct upgrade link can satisfy the named lower plan if the higher plan itself covers the requested action and resource. There is no implicit ordering or transitive upgrade.

[Product commands](../../src/domains/commerce/products.py) require a verified [operator](../../src/domains/commerce/authority.py). Only a tenant owner with `studio.commerce` and fresh issuer factor evidence can manage tenant offers. This adds an owner-only column to the DJ-11 role matrix. The other Studio roles have no commercial privilege. Platform changes require the current billing staff appointment, a reloaded provider proof, the live `staff_billing` permission and a direct `commerce.manage_commerce` permission. The ordinary staff flag, creator role, follow relationship and OAuth login confer no paid benefits. Neither operator can change another tenant's products.

Prices have immutable codes, month or year intervals, and integer amounts from zero to 9,223,372,036,854,775,807 minor units. The initial ISO currency list is explicit in [models](../../src/domains/commerce/models.py).

| Minor-unit exponent | Currencies | Example |
|---|---|---|
| 0 | JPY | 125 represents 125 yen |
| 2 | NGN, USD, GBP, EUR, GHS, KES, ZAR | 12500 represents 125.00 |
| 3 | KWD | 12500 represents 12.500 |

Reject floats, booleans, unknown currencies and negative amounts at the command boundary. Create a new price when terms change. Retiring a price stops new sales at that price. Retiring a plan stops new subscription creation and new plan-dependent publications. Existing purchases retain the original terms and remain governed by their verified periods. Provider conversion, charged amounts, refunds and reconciliation belong to DJ-13. Keep amounts separate by currency.

A plan-dependent episode needs a matching scoped stream benefit and a single plan rule for the exact draft. Only a later draft version permits replacement. Both immediate and scheduled publication recheck the rule and live scope. For a schedule the reviewed draft precedes the scheduled revision by one. Failure holds the schedule for review. Existing platform and Studio authority, rights, parent checks and asset review still apply. A missing callback denies plan release. A transfer invalidates the previous commercial binding. Resolve affected catalogue and subscriber rights with the new owner before reopening protected distribution.

## Membership and direct rights

[Membership commands](../../src/domains/commerce/memberships.py) consume `VerifiedPeriod` exclusively from a trusted server-side source. DJ-13 must verify the provider, subscription, customer, price, sequence and payment facts before constructing that value. Never deserialize it from a consumer or checkout response. The command accepts stable local source and evidence UUIDs. No provider payload, card details, customer email or access token belongs in these records.

| State | Access |
|---|---|
| Pending | None. An initiated checkout does not establish entitlement. |
| Trialing or active | Valid in the half-open period `[start, end)`. The trial end is the end of its own period. Cancellation at period end preserves that interval. |
| Past due | Only explicit grace in `[end, grace_until)`. Omitted grace denies. |
| Paused | None. A verified resume may return to active. |
| Canceled or expired | None. Both states are terminal for that source. |

The first sequence must be 1. Start in pending, trialing or active. A pending record may become trialing or active. A trial can renew, convert, pause or go past due. Active periods can renew, pause or go past due. A past-due record can update grace, recover or pause. An open record may close. A source cannot change buyer or purchased price. A changed retry, unexpected transition, skipped sequence or regressive renewal conflicts. Reconcile the authoritative history before applying missing periods. The command stores immutable period receipts. A retry returns the current subscription without reapplying the earlier period.

A direct grant is for one user, episode, stewardship generation, action, source and half-open validity period. Manual awards accept administrative, gift and promotion sources. The issuer cannot reward themselves or certify a purchase or import. Revocation records a reason and time and retains history. It removes only that grant. Independent valid rights remain effective. No second membership status, generic add-on, paid category or profile flag exists.

## How a request is decided

The trusted listener adapter constructs `Listener` and supplies a local, authoritative access-token lookup. It must verify the token type, revocation and session family and pin the intended API audience. Each access check reloads the active verified user, issuer, subject, grant, expiry, `90nutmegs-web` client, audience and `listener.<action>` scope. A supplied invalid credential fails closed, even on an otherwise public resource. An anonymous request uses `None`. Never turn a failed authentication into a guest request or construct a listener from an ID token.

1. Resolve the released episode, published parents, requested show and current tenant. Unpublished, scheduled, archived, foreign or unsupported targets deny. Reuse the content owner's release window. No category, role or cached result decides access.
2. Before either release instant, deny. A bounded preview can be eligible after opening only when it is positive and shorter than the full duration. Preview permission applies to that distinct representation alone. A missing, withdrawn or oversized preview still fails delivery.
3. During the public window, metadata and ordinary public playback are available to a guest. Public playback cannot obtain a premium rendition through the protected signer. Every other full action requires an authenticated listener.
4. For a download, programme, participation or companion sponsor decision, require an additional current eligibility record. The trusted local lookup must match the user, audience, tenant, show, episode, target UUID, specific action and expiry. The target is the device, programme, participation request or sponsor offer. Reject missing eligibility. Do not substitute a recording or media readiness.
5. Try an unrevoked direct grant for that exact action. Then, unless the visibility is direct-entitlement-only, try a qualifying subscription with a matching show or network benefit, required plan and current period. An early window also requires the separate early-access benefit. Access ends at the earliest applicable deadline.
6. Deny by default. Internal decisions contain the action, reason, plan, preview limits, revision, stewardship and supporting right where applicable. Re-evaluate at the operation boundary. A previous response, including an allowed flag, cannot authorize another command.

| Action | Further boundary |
|---|---|
| `view_metadata`, `stream`, `preview` | Public catalogue rules or a protected decision apply. A preview never supplies a full representation. |
| `early_access`, `ad_free`, `view_video` | Distinct benefits. The media owner also verifies the actual variant. |
| `download` | Device eligibility and a download right are both required. A signed URL cannot demonstrate that a file is present or deleted on a client. |
| `view_transcript`, `clip`, `comment`, `private_rss` | Separate permissions for the consuming domain. That domain still enforces its own safety, moderation and publication rules. |
| `programme`, `participate`, `companion_sponsor` | Each requires its own eligibility and right. The episode here is the product anchor. DJ-21 owns mapping actual live resources and operational admission. |

An inactive, expired or revoked right cannot authorize an action. The policy distinguishes an unavailable item, unopened window, absent login, missing subscription, direct entitlement requirement, revoked or expired right, missing early access and missing or invalid additional eligibility. The public v1 decision exposes only `allowed`, `reason`, `required_plan` and `preview_allowed`. The authenticated membership page uses `listener.membership`, an exclusive UUID cursor, default 20 and maximum 50. Its records expose price and period information without source IDs or provider records.

## Signing and revocation

[Delivery](../../src/domains/media/delivery.py) accepts a server-bound signer and permission resolver. The consumer body contains only `version` (a UUID) and `action`. Supplying a known UUID, a previously allowed decision or an arbitrary URL does not confer access.

1. In a short transaction lock the show and authorize the action. Verify current scope, published revision and a ready, unsuperseded presentation and original. For Studio, require the master from the approved publication review. Restrict the immutable media partition to the platform or the specific creator show.
2. Never sign a raw master, ordinary private upload or unlisted asset. A preview must be a different verified derivative with a distinct digest, within the episode's preview limit and shorter than its master. Full delivery requires a paid or direct basis, a rendition and an action matching its media class. Ad-free audio, premium video and early access each have separate restrictions. The download path is for eligible audio with a device binding. Ranges, HLS manifests, segments, keys, images and unsupported operations fail closed here.
3. Outside the transaction, send a bounded request through the trusted edge port. Its [DJ-04 v1](../../contracts/v1/README.md) projection uses `STORAGE_DELIVER` profile 1, the storage partition, request UUID, immutable object revision, grant ceiling and `READ_PREVIEW`, `READ_STREAM` or `READ_DOWNLOAD`. A retry of the same request must preserve ID and intent. The wire projection alone cannot enforce all product restrictions. The signer must also bind subject, audience, action, revision, target device where applicable, checksum and permitted representation. Never enable an adapter unable to enforce these requirements.
4. The entire signing operation has a two-second deadline. The URL expires within five minutes, or one minute for a preview, and within all applicable supporting deadlines. Accept only a matching response on the configured HTTPS origin with the selected variant, operation and one opaque token. Reject direct storage origins, mismatched or missing evidence, wrong URLs, timeouts and late replies.
5. Before returning a capability, repeat the authorization and selection in a second transaction. If they differ, discard the result. Audit a successful issuance without storing the URL. The transport must apply the supplied `Cache-Control: private, no-store` and `Referrer-Policy: no-referrer` headers. Keep signed URLs out of telemetry, analytics, queues and persistent storage.

Revocation prevents a subsequent issuance. A previously delivered bearer may work until expiry unless the real provider invalidates it. DJ-24 must demonstrate origin isolation, actual audience and object binding, expiry, revocation and private HLS protections. The local test signer supplies no provider evidence. No adapter is selected for production. DJ-22A owns device leases and client-side storage behavior. Legacy custom DRM remains absent.

## Consistency and recovery

Show-bound writes lock shows and stewardship before organization, principal, target and product rows. Lock multiple peers by UUID. Membership processing locks the user before plan, price and subscription. Mutations and receipts commit together. Retry keys are scoped to the actor or verified source. The request fingerprint binds the operation and inputs. Retry the exact operation after a transient failure. Reconcile a changed request or sequence gap. Never grant from a cache during an outage.

Audit records hold UUIDs, action, reason, version, time, correlation, request digest and relevant period facts. Limit access to authorized operators. On suspension, reject new listener access immediately. A verified cancellation can still close a subscription. Apply identity erasure and finance-specific retention rules to the referenced records before production. Preserve receipts, restricted crosswalks, original prices and periods during reconciliation.

## Historical mapping for DJ-23

| Historical concept | Target and reconciliation |
|---|---|
| Plan and monthly or annual fields | Map stable reviewed product codes, benefit scopes and separate price rows. Validate currency and exact minor-unit conversion. Hold ambiguous values. |
| Subscription and membership wrapper | Map one verified user, price and source sequence. Reconcile paid periods, grace, trial, cancellation, provider evidence and totals by currency. Preserve source identifiers in the restricted crosswalk. No wrapper table is carried forward. |
| Direct entitlement | Resolve the concrete episode, issuer, action, source, validity and revocation. Quarantine unresolved generic targets and conflicting evidence. |
| Required plan, network and categories | Restore the explicit plan rule against the reviewed revision and tenant. Reconcile each network link. Categories remain editorial. |
| Add-ons and old offline packages | Keep evidence for owner review. Infer no benefits from speculative add-ons or old DRM licences. No legacy record is erased or migrated by this concern. |
