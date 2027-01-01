# DJ-14 · Listener progress and handoff

The [playback domain](../../src/domains/playback/) owns listening history, temporary session leases, app installations and playback preferences. [DJ-12](../dj-12/ACCESS.md) owns every access decision. This contract issues no playback URL, device licence or proof of entitlement.

The [v1 API profile](../../src/api/v1/playback.py) is isolated. Its [OpenAPI document](../../contracts/playback/v1/openapi.yaml) is generated from that URL configuration. The deployed URL configuration and public schema are unchanged. The tests exercise DRF with trusted server context. No production browser route, bearer scope or guest issuer has been enabled.

## Trust and privacy

- A trusted resource adapter constructs a `Player` after checking the [Listener grant](../../contracts/IDENTITY_CLIENT_CONTRACT.md) or the [guest binding](../../contracts/bff/v1/README.md#listener-guest-handoff). It sets `playback_principal` on the internal Django request. Reject a malformed authenticated request instead of falling back to guest. Never map an incoming header, JSON user ID, browser session, guest UUID or device label directly to that attribute.
- Use `listener.progress` for owner state and the DJ-12 scope for the requested action. Each account check reloads the live user and verified token through the existing `Listener` boundary. Active grants, issuer, audience, client, expiry, release windows, tenant stewardship and benefit decisions remain authoritative. Recheck on create, transfer, active refresh, retry and checkpoint. A lease’s expiry is an inactivity deadline. It cannot extend the access token, provider rights or commercial period.
- Bind a random installation UUID on the server side without fingerprinting. Device inventory includes a separate revocation UUID, current-device indicator, registration time and last session activity. The user can inspect only their own active installations. Keep raw installation IDs, account details, tokens, device fingerprints, programme eligibility, guest proofs and storage locations out of the response. Revoking a playback installation closes its lease and rejects further use of that installation. Issuer device logout and offline download leases have separate owners.
- A guest proof must be current, issued and unclaimed, with at most seven days remaining. Its stable internal UUID is distinct from the raw credential. The trusted BFF must map the verified DJ-06F reference to that UUID and immutable expiry. Anonymous playback is limited to eligible public streams. Store at most 50 guest episode positions. Do not reuse a revoked installation, guessed binding or expired guest reference.
- Treat positions and session times as private personal data. Return private, no-store responses. Keep request bodies, credentials and listening identities out of telemetry. Purge expired guest histories in bounded transactions with `purge_expired`. Schedule the purge and enforce account-erasure obligations under [ADR 0004](../adr/0004-data-lifecycle.md) before activation. Disabled accounts immediately lose access. Product state is separate from any consented analytics.

## Commands

| Operation | Behavior |
|---|---|
| `POST /api/v1/me/listening-sessions/` | Supply an `Idempotency-Key` UUID and `episode`. Optional fields are `restart`, `rate_milli` and `programme`. The server selects the owner, tenant, installation, media duration and mapping. Return 201 with the session location and strong ETag. |
| `GET /api/v1/me/listening-sessions/active/` | Return 204 if no unexpired lease exists, otherwise return the reauthorized active state and ETag. A second device must explicitly transfer using that validator. |
| `PATCH /api/v1/me/progress/{episode_id}/` | Supply `If-Match` and exactly `sequence`, `event` and `position_ms`. The ETag binds session UUID and version. A successful response supplies the next ETag. |
| `GET /api/v1/me/continue-listening/` | Use an optional signed cursor. Default five candidates and maximum ten. Exclude completed, zero, inaccessible, withdrawn, remapped and programme positions. |
| `GET /api/v1/me/playback-devices/` | List up to twenty unrevoked installations, most recently registered first. |
| `DELETE /api/v1/me/playback-devices/{device_id}/` | Revoke an owned installation from a current registered device. Preserve the listener’s saved position. |

The profile uses 400 for malformed inputs, 401 for missing server authority, 404 to conceal inaccessible objects, 409 for state conflicts, 412 for stale versions, 428 for missing preconditions and 429 for premature periodic writes. On 409 `collection_changed` discard the old cursor. On a stale session refresh the active state. Never silently overwrite another device.

## Ordering and completion

One locked listener history serializes creation, handoff, merge and mutation. A conditional unique index allows one playing or paused session per history. A session points to the sole durable position for the owner, episode and optional programme. PostgreSQL treats the absent programme as one distinct on-demand key. Session loss leaves the saved position intact.

A start key is scoped to the history and bound to the installation, requested episode, programme, previous validator, restart choice and speed. Repeating the same active start returns current state without resetting it. A changed request conflicts. To transfer an active lease, obtain the latest ETag, submit it as `If-Match` from the receiving device and use a new key. The transaction rechecks the destination, stops the previous session and resumes the latest accepted position. A closed or expired lease cannot write. After ten idle minutes a fresh start may resume without the previous validator.

Each session starts at version 1 and sequence 0. Submit the exact next sequence and current version. Only an identical retry of the last accepted checkpoint at the same progress revision returns the previous result. Changed retries, sequence gaps, implicit rewinds and superseded devices cannot overwrite progress. Refreshing an active view does not advance the lease.

- Report original media time using integer milliseconds from zero through the verified duration. Never multiply positions by speed or convert silence-trimmed wall time to media time. The compatibility function converts a nonnegative integer number of legacy seconds once. An omitted completion signal leaves completion unchanged.
- Send periodic heartbeats no more frequently than every 15 seconds. A premature heartbeat writes nothing. Send pause, resume, explicit seek, restart, close or completion at the corresponding action. A seek can move backward while paused or playing. Resume must match the paused position. Close retains progress.
- Only an explicit completion at or above 95% sets the completion time. A seek alone cannot complete an episode. Replaying a completed item requires an explicit restart at zero. Start and restart count plays. A transfer or duplicate checkpoint does not. No analytic completion event is emitted.
- The continuation selector uses a descending last-played and UUID cursor bound to its owner, history revision and 15-minute expiry. It authorizes only one bounded candidate page. A page may be empty with a next cursor when candidates lost access. Any accepted change to the history invalidates a previous cursor.

## Guest consumption and preferences

After the BFF verifies the owner and rotates the guest session, the future DJ-15 merge coordinator can call `merge(listener, guest)` in its transaction. It verifies the reference owner and expiry, locks both histories and copies only missing on-demand positions. Existing account records always win, including a deliberate rewind or restart. Never import devices, active sessions or keys. Discard remaining guest playback records and retain a consumed binding until its original expiry. Repetition by the same account moves zero records. A different owner is denied. DJ-15 still owns the library and queue merge receipt and queue order.

The internal `configure` command sets global or per-show skip and rate preferences. Use an authorized episode to resolve the show. The session rate takes precedence over per-show and global settings. Default speed is 1000 thousandths, with a range of 500 through 3000. Rewind defaults to 15 seconds and forward to 30, each within 5–120 seconds. Chapter and sleep-timer control, optional effects and quality selection stay with their respective owners. Do not add a second profile or derive analytics from these controls.

## Programme boundary

A trusted [descriptor](../../src/domains/playback/authority.py) supplies the exact episode resource, independently validated programme gate, epoch, mapping revision, offset, duration and expiry. Use the current local projection only. No external I/O may occur inside these transactions. Reject missing, mismatched or expired evidence. A programme requires DJ-12 programme access and eligibility even when the episode itself is public.

Media position remains relative to the supplied interval. The returned programme time is the offset plus the media position. Seek and reconnect within the same mapping preserve that relationship. A changed mapping or epoch invalidates ordinary refresh and resume. Require a verified new mapping, explicit restart and the current session validator when replacing an active lease. A lower revision or a conflicting mapping at the same revision within an epoch is refused. On-demand history remains independent.

This is local GF-A4 evidence. EC-ADR-11 and EC-ADR-18 remain proposals. The DJ-21 and media owners must qualify actual descriptor provenance, timing, reconnection and discontinuity at the external integration gate. The contract confers no control over live placement, delivery, recording, sponsor eligibility or runtime state.
