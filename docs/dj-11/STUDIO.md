# Creator Studio v1 · application contract

DJ-11 defines the [application interface](../../src/api/v1/creators.py) and [authorization policy](../../src/domains/creators/authority.py). Django owns organizations, creator profiles, team authority, show stewardship and editorial decisions. [Identity](../../contracts/IDENTITY_CLIENT_CONTRACT.md) owns sign-in, account state and assurance. [Content](../../src/domains/content/services.py) owns the catalogue and release transitions. Media owns verification and lifecycle. See the [review packet](REVIEW_PACKET.md) for evidence, rollback and remaining qualification.

## Trust boundary

The first argument, `Studio`, must come from a trusted server adapter. It contains the immutable authenticated subject, access grant identifier, exact server-configured resource and a current grant lookup. Use only the qualified access-token path. The trusted lookup must verify token type, grant family, revocation, issuer binding and factor provenance. It must operate on authoritative local state without network calls inside database transactions. On absence or verification failure, deny the action. Never deserialize this object, a mandate, a factor or a membership from request data.

Each interactive action checks the current active Django user and verified primary address, subject and grant match, issuer, `90nutmegs-studio` client, resource, expiry and individual scope. Staff permissions, a Listener token, an identity token or an issued recording confer no Studio powers. The requested tenant UUID only identifies the scope to check. The application reloads membership and stewardship from PostgreSQL. No permission cache, staff grant, BFF session or token is minted here.

The v1 functions accept typed UUIDs and DJ-07 draft/target values. The invitation, decision and release bodies also have strict DRF serializers. There is no mounted Studio route or public OpenAPI change. Only tests supply a grant lookup today. Before routing, qualify the exact resource, scopes and current issuer-backed step-up with the real Studio BFF. Keep the existing isolated issuer registration and its qualification scopes intact.

## Authorization matrix

Each column requires its corresponding `studio.` scope in addition to the row's permission. For example, a publisher with only `studio.read` cannot approve. Team changes, ownership transfer and publishing require issuer-proved TOTP or WebAuthn with `proved_at <= now < proved_at + 5 minutes`. Grant expiry can shorten that window.

| Role | read | edit | media | publish | team | network | transfer |
|---|---|---|---|---|---|---|---|
| Owner | yes | yes | yes | yes | yes | yes | yes |
| Admin | yes | yes | yes | — | limited | yes | — |
| Publisher | yes | — | — | yes | — | — | — |
| Editor | yes | yes | yes | — | — | — | — |
| Producer | yes | — | yes | — | — | — | — |
| Viewer | yes | — | — | — | — | — | — |

The protected organization owner is an implicit member. Ownership is never an assignable team role. An admin can manage only editor, producer and viewer roles, including the prior role on changes. Nobody can alter their own membership or the owner through team commands. Except for the owner, each profile has one versioned membership per organization. Removing it disables the row. Rejoining increments its version, so an earlier authority cannot resume.

## Operations and preconditions

Use an opaque nonzero UUID `key` for each create, invite, proposal and submission. The actor and key identify a retry. After current authorization, the service checks the original intent digest including the tenant, action and applicable version. An identical retry returns the existing resource. Reuse with different input conflicts. Reload after a conflict. Never treat an earlier receipt as permission.

Use a quoted strong tag `"UUID.version"` for profile, membership, catalogue and review changes. A stewardship tag has the separate form `"steward-UUID.version"`. It tracks the owner assignment independently of a content revision. Weak tags, wildcards and tags for another object or purpose are invalid. A `Target` carries show ID, kind, object ID and version. Server code must bind it to the requested route and validate the matching revision.

| v1 calls | Inputs and output |
|---|---|
| `save_profile`, `organization` | Use `studio.edit` for the actor's own display name and bio. Omit the tag only on creation. An existing profile with `studio.team` and fresh proof can create an organization and becomes its owner. |
| `invite`, `invitations`, `accept`, `change_member` | Invite with recipient user UUID and role. The named recipient can list pending offers with read scope and join with a profile and fresh team proof. Acceptance returns membership ID, role and tag. Supply that tag for changes, including removal with a null role. |
| `network`, `associate` | Create a named grouping with description. Set inclusion using a boolean, a show and its stewardship tag. Repeated identical inclusion is a no-op. Network membership gives no authority or paid benefits. |
| `shows`, `episode` | Show summaries include status, version and stewardship tag. Filter by an in-tenant network. Pages use an exclusive UUID `after` cursor, default 20, range 1–50. Episode reads require both parent and episode and return metadata, status and tag. |
| `transfer`, `transfers`, `accept_transfer` | Source owner proposes a destination organization with the current stewardship tag. The destination owner reads the pending offer and accepts with that same tag. Success returns the incremented tag. Pending invitation and transfer lists each return up to 25 in UUID order. Pass the last UUID as `after` for another page. |
| `create`, `edit` | Supply a [show, season or episode draft](../../src/domains/content/commands.py). Edit requires the current target and tag. The result gives ID, status and tag. Ownership, role, parent and publication state cannot be set by editing the draft. |
| `submit`, `decide` | Submit the draft tag and exact verified asset version, or no asset for a season. The result identifies the pending review and its own tag. Decide against that review tag and draft target. Values are `approved`, `rejected` and `revoked`. Approval requires `rights_ticket`. |
| `publish`, `cancel` | Supply the draft tag and a body containing `review`. For a schedule also supply both `when` with an explicit offset and `zone` as an IANA time zone. Cancel a schedule using the current scheduled tag. Each transition returns the new version. |

Domain commands [revoke_invite](../../src/domains/creators/teams.py) and [rescind](../../src/domains/creators/networks.py) close outstanding offers. [media_editor](../../src/domains/creators/editorial.py) supplies the DJ-09 resolver restricted to media on one show. Never dispatch arbitrary domain functions from the wire.

The future transport should reject invalid input with 400, require authentication with 401, deny an unauthorized scope or object uniformly with 403 and give a fresh-factor challenge only to the authenticated actor. Use 428 for `precondition_required`, 412 for `stale_version` and 409 for state or retry conflicts. Keep internal details, tenant existence, grant identifiers, object keys and credentials out of error responses. These are integration mappings. The application currently returns typed values or raises validation, permission or conflict exceptions.

## Joining and transferring

An invitation targets an existing active verified account by UUID. It is an in-app offer with a 48-hour exclusive expiry. It contains no email address or bearer link. Allow one pending offer per organization and recipient, closing expired offers before replacement. Acceptance locks the offer, checks the intended recipient, the inviter's current account, authority version and ability to delegate that role, then records acceptance and membership atomically. A closed or expired offer cannot be consumed.

Create a Studio show and its single stewardship row in one transaction. A show can appear in several networks within that tenant. A transfer requires different organization owners. The source owner's fresh offer expires at the earlier of grant expiry and five minutes from factor proof. The destination owner must separately authenticate and step up. A completed offer is a recorded decision. The second step checks both active verified accounts, the unchanged source owner, destination, version, revocation and time window. The source can rescind an open offer.

Lock the show and stewardship before the affected organizations and accounts, sorting peers by UUID. Membership-only changes start at the organization and never acquire a show afterwards. Reject a transfer with any scheduled show, season or episode or with pending, issuing, unknown or issued media ingress. Resolve these first. Acceptance closes the proposal, drops source network links, advances the single assignment and records both organizations in the audit transaction. Any failure rolls the whole transaction back.

Show, child and media identities stay stable. For Studio media the immutable storage partition is the show UUID. The organization controlling access is resolved from live stewardship on each use, including after storage calls. The existing platform partition is separate. A prior organization cannot use an old approval, link or media resolver to act for the new one. No automated owner replacement follows suspension or erasure. Preserve the protected reference, deny the inactive account and require reviewed recovery or succession and privacy handling.

## Editorial lifecycle

1. An editor submits a specific draft revision. Check its persisted digest, title, description and current stewardship. Bind one open review to this revision, stewardship version and the exact verified registration.
2. Shows require language and ready original image artwork for that show. Seasons accept metadata alone. Episodes require a public availability instant, positive duration and a ready original audio or video master for that episode with the same duration. Reject missing, foreign, superseded, withdrawn or derived versions. Hold premium and plan-dependent release for DJ-12.
3. An authorized publisher independent of both the submitter and the current revision's author attests rights with a nonzero ticket UUID. It references a human rights decision. No automated rights clearance service is assumed. A pending review can be rejected or revoked. An approved review may be revoked while the item remains a draft. Editing changes the revision and requires a new review.
4. The same approver with unchanged authority and fresh proof may publish or schedule the exact approved draft. Recheck the asset and all parents. For a schedule, require a future instant with an offset valid in the stated zone. Persist UTC and the original zone. Publication creates the existing durable DJ-07 `PublicationIntent` in the transaction. There is no new event type or external dispatch.
5. [The scheduler](../../src/config/publish_catalogue.py) treats that decision as delegation for a single scheduled version. It requires no stored bearer token. Recheck the account, current membership or owner, stewardship, approval and matching rights ticket, scheduled digest, parent state, due time and asset. A stale delivery has no effect. A policy failure leaves the item scheduled and counts it as held. Investigate holds and cancel back to draft before changing the decision. Cancellation requires a fresh publisher and a new review before another release.

A producer can help supply media. Only a qualified editor selects it for review. A recording, a media processing result or a successful upload cannot approve an episode. Publication creates no playable URL, paid benefit, sponsor decision or permission to participate in a broadcast.
