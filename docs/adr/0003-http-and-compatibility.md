# ADR 0003 · HTTP conventions and legacy compatibility

**Proposed for DJ-01 review · 26 November 2026.**

The approved reference has 174 non-admin URL leaves, including format suffixes, schema and duplicate patterns. Existing clients and deployed traffic have yet to be inventoried. The target needs stable contracts for three BFFs, controlled retirement of legacy URLs and a way to distinguish a retry from a new mutation. [Pinned routes and methods](../dj-00/routes.json) · [Observed examples](../dj-00/fixtures/http.json)

## Public contract

Use `/api/v1/` and resource-oriented paths with trailing slashes. Give mutations with distinct authorization or state transitions explicit commands. Register normal Django URLs and feature-local DRF representations. Keep canonical show/episode UUIDs stable. Human-facing URL resolution may use an issued slug or alias. Reserve operational probes outside the versioned business API. OIDC endpoints come from verified issuer discovery. Immutable public IDs and a major URL version make breaking client changes observable. Additive optional fields stay within v1. Publish breaking wire or semantic changes under a new version with a consumer migration window.

Use separate summary, detail, playback and operator projections. A show card can expose `follower_count` and viewer-specific `is_following`. Keep identities, private storage keys, tokens, moderation notes and nested unbounded collections out of public payloads. Paid metadata can be visible without an authorized stream URL. Server policy chooses visibility before projection, also for feed, search snippet and cache responses. Authenticated or capability-bearing responses are private and `no-store` where credentials are present. Cache public catalogue representations only under an explicit publication/access policy.

- **Collections.** Use keyset cursors with an opaque, integrity-protected cursor bound to sort, filter, viewer/tenant scope and expiry. Default 25, maximum 100. Reject invalid, expired or mismatched cursors with `400 invalid_cursor`, and invalid/excess page size with `400 invalid_page_size`. Return `{"results": [], "next_cursor": null}` on the final empty page. Sort immutable feeds by `(published_at, id)` descending with a first-page upper bound. Never page a private collection using an unscoped count. When ordering can change, use a revisioned snapshot or explicitly invalidate the cursor. For a reordered queue return `409 collection_changed` and let the client restart.
- **Writes.** Use `POST` for create/commands, `PATCH` for named partial fields and idempotent `PUT`/`DELETE` for simple relationships. Omitted fields preserve their value; reject a null that violates the contract. Return `201` with a resource location on creation, `200` for returned state, `204` for a completed empty mutation, or `202` with an owned job reference for accepted asynchronous work.
- **Conflicts.** Version mutable aggregates. For edits, transfer, publication and reorder require a strong `If-Match` validator from the editable representation. Missing precondition gives `428 precondition_required`; stale gives `412 stale_version`. A valid version in an illegal state gives `409 invalid_transition`. Commit a single version increment with the state change. Cache validators for public summaries are separate from edit preconditions.
- **Retries.** For payment initiation, upload finalization, job submission and other retryable creates, scope an `Idempotency-Key` to authenticated actor/service, tenant and operation. Store a canonical request digest, outcome/resource ID and expiry transactionally. Same key and payload return the original resource/outcome after current authorization. A different payload gives `409 idempotency_conflict`. An in-flight request returns its operation reference or a retryable pending response. Never replay an expired capability or a private result after access changed. Provider event IDs, queue-merge receipts and financial transaction uniqueness survive the HTTP retry window.
- **Errors.** Return a stable machine code, readable message, allowlisted field details and a server-generated request ID. Use `400` for malformed input, `401` with an appropriate challenge for absent/invalid credentials, `403` for an authenticated denied action or required step-up, and `404` when existence must be concealed. Use `429` with `Retry-After` for throttling and `503` for a temporary dependency failure. Never turn an unavailable access check into an allow. OAuth protocol endpoints retain their standard error formats.

Example for an authenticated, visible episode whose full stream requires a subscription:

```json
{
  "error": {
    "code": "subscription_required",
    "message": "A qualifying subscription is required for full playback.",
    "details": {}
  },
  "request_id": "8090ff58-1dc3-4e62-9453-5aa4162cacde"
}
```

## Migration decisions for frontend consumers

These are proposed v1 destinations and behaviors. DJ-02 establishes the initial OpenAPI baseline and later domain concerns implement their endpoints. DJ-23 owns compatibility contracts and deployed caller evidence.

| Legacy method and surface | Proposed v1 operation | Compatibility decision |
|---|---|---|
| GET `/api/rest/web/apps/podcast/<slug>/` and episode detail | GET `/api/v1/shows/{id}/` or `/api/v1/episodes/{id}/` | Keep issued slugs/UUIDs and old child-show-to-season resolution. Translate old URLs and payload shape where traffic requires it. A hidden or unknown target stays hidden. |
| GET `…/media/streaming/episodes/{id}/stream/` | POST `/api/v1/episodes/{id}/playback-capabilities/` | Preserve public full, permitted preview and protected HLS denial. A legacy adapter can translate the authorized GET. Never redirect a signed capability through a public cache. |
| PATCH `…/podcast/episode/<slug>/update-playback` | PATCH `/api/v1/me/progress/{episode_id}/` | A seconds-only checkpoint has defined partial semantics. Legacy seconds convert once to the target timeline in milliseconds. Completion omitted means preserve existing completion unless a documented playback event changes it. Keep history private. |
| POST `…/profile/subscribe/`, GET `…/profile/subscriptions/podcast/` | PUT or DELETE `/api/v1/me/follows/shows/{id}/` and GET `/api/v1/me/follows/` | Give the caller a desired follow state and a successful owner-scoped response. The observed legacy toggle can mutate then return 500. Keep a toggle adapter only for an identified caller with a safe retry plan. |
| `…/queue/`, `add/`, `clear/` and episode removal | `/api/v1/me/queue/` and versioned item commands | Bind a guest queue to server-issued session proof, an account queue to the live user. Recheck scope on merge and retain authenticated order. |
| Dashboard PATCH/DELETE at the same episode audio path | PATCH or DELETE `/api/v1/studio/episodes/{id}/audio/{asset_id}/` | Resolve both methods deliberately. Require studio grant, tenant stewardship and asset ownership. Reconcile legacy staff clients before removing their route. |
| Dashboard memberships, operator schemas and provider callback | Authorized `/api/v1/admin/…`, restricted schema and a separate signed provider endpoint | A selected BFF, an email domain or end-user token cannot authenticate a callback or grant admin access. |

For each active alias, record old route/method, semantic differences, client owner/version, replacement, deprecation date, usage measure, removal window and rollback owner. Preserve read links during migration and keep writes on one authoritative service per cohort. Switching BFFs first requires contract snapshots, correct independent sessions and comparison against the synthetic denial/ownership cases. End legacy resolution only after measured disuse and approved cutover. During rollback restore the adapter or previous compatible client contract and retain the stricter authorization. [DJ-00 compatibility matrix](../dj-00/DOMAIN-MATRIX.md)
