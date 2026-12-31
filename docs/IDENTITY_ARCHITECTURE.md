# Identity architecture — native Django and allauth (v1.1)

**Decision:** user approved 26 November 2026. Replaces historical Clerk runtime prescriptions. Django Auth + django-allauth are required. ADR 0008 approved qualification of Django OAuth Toolkit for the central OIDC role in DJ-06D. No separate identity service at launch; logical boundaries permit later extraction. Exact production domains, policies and package versions are approved in DJ-01/03/06D, not assumed already configured.

## Ownership and boundaries

| Concept | Canonical owner |
|---|---|
| User, immutable public ID, account status | Django custom user (initial migration in DJ-02) |
| Email verification, passwords, recovery, login flows | Django Auth + allauth account |
| Upstream social identities | allauth socialaccount; Google/Apple initially, Facebook optional |
| MFA, passkeys, session inventory | allauth MFA/usersessions and Django session infrastructure |
| OIDC grants, tokens, client registration and central session | Single qualified OIDC issuer |
| RP application session | Each Next.js BFF separately |
| Staff permissions, object access | Django groups and domain policies; no automatic grants from claims |
| Creator team roles, subscriptions and entitlements | Creator and commerce domains, not auth provider |
| Migration mappings | Explicit legacy issuer/subject map; not a runtime login method |
| Machine authentication | Separate scoped service credentials, not user tokens |

Do not reimplement password hashing, MFA, OAuth or WebAuthn cryptography. Avoid duplicate allauth models and custom token engines. Public user ID is immutable, not an email or third-party subject. Decide DB uniqueness, collation/normalization, account states and profile separation before the first migration. Email verification is not sufficient proof of ownership of another account. No automatic email-only account merging.

### Account foundation implemented in DJ-06A

`identity.User` remains the single credential row. Its UUIDv4 identifies the account through email changes. The existing manager resolves the canonical login address. `active_account(user_id)` reloads eligibility from PostgreSQL. An optional, owner-only profile stores a display name and IANA time zone. A change to either field grants no permission. Django groups and individual permissions govern platform actions. Each product domain checks its own tenant membership and object access. [Models](../src/domains/identity/models.py) · [Account and subject lookups](../src/domains/identity/selectors.py)

`set_account_status` changes Django's `is_active` flag and writes its audit record in one transaction. It reloads and locks the operator and target, checks active staff membership and the `identity.manage_account_status` permission, and rejects self-directed transitions. Changing a staff or superuser account requires a different active superuser. DJ-06G retired the development admin forms for credentials, groups and account status. Staff qualification exposes a dedicated read-only audit console. A stale record save that would reverse a newer decision fails at the database boundary. For independent changes such as a login-key update, write only the fields the operation owns. [Status service](../src/domains/identity/services.py) · [Database guard](../src/domains/identity/migrations/0002_account_foundation.py)

Status audit records contain the operator and subject UUIDs, action, UTC timestamp, correlation UUID and a sequence ID. Give the status writer insert and sequence access plus the column reads required by the database guard. Restrict audit reads and retention deletes to their designated roles. ADR 0004 sets 365 days for minimal privileged audit data. DJ-06H owns lifecycle publication and erasure, and DJ-25 owns production retention and restore drills. [Data lifecycle](adr/0004-data-lifecycle.md)

### Browser accounts implemented in DJ-06B

The account host serves allauth HTML and its browser-only JSON API. An address becomes a usable account identity after proof in the initiating session. The same canonical address and live user are checked again on login and recovery. Django and allauth own password authentication, verified primary changes and password reset. PostgreSQL guards ownership across their tables. Shared Valkey tracks submission limits. The provisional proof lifetimes, delivery guarantees and pending-registration expiry are recorded in the account decision. [ADR 0006](adr/0006-browser-account-proofs.md) · [Browser client contract](../contracts/IDENTITY_CLIENT_CONTRACT.md#browser-accounts)

### Upstream social identity in DJ-06C

The central host accepts Google and Apple authorization-code callbacks. The allauth provider and subject identify a local binding. A verified, unused mailbox can establish a new account. Returning subjects keep the same local account when their contact changes. Connecting an existing local account requires a separate authenticated request and recent password reauthentication. Account storage holds the binding and timestamps. Provider credentials live in deployment configuration, and exchanged tokens are transient. [ADR 0007](adr/0007-upstream-social-identity.md) · [Client flows and registration](../contracts/IDENTITY_CLIENT_CONTRACT.md#social-accounts)

## Topology

```mermaid
flowchart TD
  L[Listener browser] --> LB[Listener Next.js BFF]
  S[Studio browser] --> SB[Studio Next.js BFF]
  A[Admin browser] --> AB[Admin Next.js BFF]
  LB --> I[Central Django OIDC issuer]
  SB --> I
  AB --> I
  I --> G[Google / Apple]
  I --> U[(Django identity and session storage)]
  LB --> R[Django REST API]
  SB --> R
  AB --> R
  R --> U
  R --> D[Domain access policies]
```

The illustrative auth origin is `https://auth.90nutmegs.com`, not a claim of registered or owned domains. One central host owns its authentication cookie and WebAuthn RP ID. Each RP gets a host-only session cookie and has independent client registration, credentials, callback allowlist, access scope and session policy. Browser navigation through the issuer enables SSO; never share wildcard cookies or refresh tokens. Central branded auth pages may use Django templates or same-origin headless APIs; headless does not issue a competing API token family. No authorization request is handled by the media plane.

## OIDC and API security decision

- Use authorization code flow with mandatory PKCE S256, state, nonce, confidential web clients, precise HTTPS callback/logout URLs per environment and static registration. Disable unsupported/unnecessary flows, dynamic registration and metadata fetching. Do not accept wildcard redirects. Keep client secrets and signing keys in a secret manager; no credentials in configuration examples.
- DJ-06D qualified opaque business access tokens using the toolkit’s published DRF integration and local PostgreSQL state. The API checks issuer, exact client and resource, scope, expiry, revocation and the live account. RPs verify ID tokens against the issuer’s keys and the intended client, nonce and expiry. [Provider qualification](dj-06d/REVIEW_PACKET.md)
- Provisional policy for ADR/testing (not a final deployment setting): user access token 5–10 minutes, authorization code at most 60 seconds, ID token at most 5 minutes; finite refresh token lifetime and absolute login-session cap, admin shorter than studio/listener; refresh rotation with replay response and serialized BFF refresh. Confirm library settings semantics (sliding expiry does not equal absolute cap). Set measured revocation propagation bound; disabled users and staff permission removal denied immediately at API. Do not rely on expiry alone for privileged access. Use secure storage, overlap old/new verification keys through token and JWKS cache expiry, emergency revoke and restore procedure.
- Local logout clears RP session and applicable grants; central/global logout clears issuer session and invalidates other RP sessions/grants or causes denial within approved bound. Test actual supported mechanisms, including revocation and back-channel behavior; do not assume a browser logout revokes every token. Require reauthentication for critical account changes.
- Django REST verifies client and scope and separately enforces domain permissions with current account, membership, staff grants and object ownership. ID token authenticates RP session only. Auth assurance for admin requires verified recent MFA evidence tied to issuer/session, not self-asserted claims. Staff sessions are provisioned, restricted, short, subject to MFA/step-up and audited. Creator financial/publishing operations use domain-specific step-up. No public admin registration.

## Qualification and fallback

The first qualification used django-allauth 65.23.0. Its rotating refresh token extended Studio’s absolute deadline by five minutes on the first renewal. The reviewer approved ADR 0008 on 3 December 2026, authorizing an isolated trial of Django OAuth Toolkit 3.4.1. Django Auth owns the user UUID. Allauth continues to handle browser accounts, social identity and authentication records. [Approved decision](adr/0008-central-issuer-qualification.md) · [Original qualification](https://github.com/Leydotpy/90-Nutmegs-db/blob/5d47eb17661dc3b98282f0f5b5cbe896e5797b8e/docs/dj-06d/REVIEW_PACKET.md)

The replacement uses the toolkit’s native code, hashed opaque access and refresh tokens, signing, rotation, and family revocation. A PostgreSQL record binds the toolkit grant and refresh family to the verified user, client, issuer and original allauth sign-in. The authorization deadline is immutable. Local DRF validation reads authoritative token and account state on each protected request. The standalone test profile registers Listener and Studio and reserves Admin for verified staff assurance. Enabling an issuer in the application requires a separate review decision. [Qualification evidence and boundaries](dj-06d/REVIEW_PACKET.md)

### MFA and device lifecycle qualified in DJ-06E

The isolated account profile uses the exact central HTTPS origin as the WebAuthn origin and its hostname as the RP ID. Chromium completed a user-verified passkey ceremony. Allauth owns factors and device inventory. Django owns the browser session, with a seven-day idle and 30-day absolute maximum measured from primary sign-in. A grant is bound to its originating device. Protected access and renewal recheck the live session, verified owner and account status. Ending a device denies its grants on their next use. The approved ADR 0009 qualification builds a separately versioned allauth recovery provider. First display persists only independently salted Django verifiers. Redemption, first display and rotation serialize on the recovery row, and incompatible sets and their sessions are retired on migration. The product profile keeps factor enrollment closed pending a separate activation decision. [Qualification and measured results](dj-06e/REVIEW_PACKET.md) · [Approved ADR 0009](adr/0009-one-way-recovery-codes.md)

### Three-client SSO qualified in DJ-06F

The account issuer and each relying party have separate HTTPS origins. A confidential BFF stores its own OAuth transactions, opaque sessions and grant credentials. The browser receives a host-only cookie and a CSRF token. The BFF renews once per session and checks live issuer state before serving authenticated data. The Listener guest handoff binds a server-issued reference to the verified owner in PostgreSQL. The Admin identity-only grant ends at the earlier of the original session limit or the five-minute MFA deadline. Losing staff status or the qualifying authenticator denies subsequent use. DJ-06G owns privileged access. [BFF contract](../contracts/bff/v1/README.md) · [Qualification evidence](dj-06f/REVIEW_PACKET.md)

### Staff authorization qualified in DJ-06G

PostgreSQL stores each reviewed appointment with one role, one enrolled factor and an immutable tenure. A live Django permission in the matching group can narrow that appointment. A staff resource request checks the exact Admin resource and scope, the originating device, grant family, current account and fresh issuer-recorded MFA. A change to the role or reviewed factor retires the old proof. Two distinct custodians authorize appointments. Deprovisioning takes one authorized actor, and two independent recovery custodians may appoint a responder for 15 minutes. The dedicated Django console exposes staff audit evidence to an audit-authorized session. Product activation requires a separate decision. [Staff access contract](../contracts/staff/v1/README.md) · [Qualification and rollback](dj-06g/REVIEW_PACKET.md)

### Account lifecycle and erasure in DJ-06H

Identity publishes ordered ACTIVE, SUSPENDED, DELETION_PENDING and DELETED transitions through the DJ-05 outbox in the account transaction. Suspension retires grants and indexed Django sessions. Reactivation requires a fresh sign-in. Owner erasure requires recent central reauthentication, removes credential authority immediately, respects contact and profile holds and reaches completion after all required data-owner receipts. The restricted legacy subject crosswalk has an offline synthetic rehearsal. [Operations and downstream contract](dj-06h/LIFECYCLE.md) · [Clerk reconciliation](dj-06h/LEGACY_RECONCILIATION.md)

## Reading the DJ-06 acceptance results

Use the [integrated test matrix and release boundaries](dj-06/REVIEW_PACKET.md) with the [account contract](../contracts/IDENTITY_CLIENT_CONTRACT.md). The [BFF v1 routes](../contracts/bff/v1/README.md) specify `POST /auth/sign-in` for the application. The account host handles the separate credential form. The three reference applications use the same issuer and each keeps a separate local session.

The profiles build on one another. The protocol suite reserves Admin. The SSO suite permits a staff identity session after recent MFA and denies privileged resource access. The [staff profile](../contracts/staff/v1/README.md) adds the reviewed appointment, live permission and exact Admin resource. The lifecycle suite verifies that a confirmed global logout ends access and renewal across all three, including that privileged session.

These results cover the installed issuer and disposable local clients. Enabling the issuer, recovery provider or staff surface in the application requires a separate decision. DJ-24 owns the deployed clients and real provider checks. DJ-25 and DJ-26 retain operational qualification and cutover.

## Operational responsibilities

Provision mail delivery, verification/recovery abuse limits, shared rate limit cache, monitoring/alerting, credential redaction, privacy retention, incident response, key rotation, backup/restore, availability and security dependency updates. Fail closed if authorization or required assurance cannot be checked. Verify recovery without exposing account existence or bypassing staff MFA. Use library-backed recovery codes and passkey origin binding. No real account secrets in tests or telemetry. Retain only necessary upstream claims and tokens. Review actual provider credentials and data processing before release. For future native clients, add explicit public OIDC clients with PKCE and OS secure storage through a later ADR, not browser client secret reuse.

## Legacy identity

The historical SF-05 implementation remains evidence, not an auth dependency. DJ-00 inventories, DJ-06H designs mapping and recovery, DJ-23 rehearses ETL and DJ-26 authorizes cutover. Do not assume passwords or provider tokens can be exported. Map legacy stable subjects and foreign keys, quarantine ambiguous identities, verify recovery/relink and preserve entitlements. Require fresh staff provisioning and MFA. Normal APIs reject legacy Clerk tokens. No production changes without approval.

## Primary references (checked 26 November 2026; recheck at execution)

- https://docs.allauth.org/en/latest/release-notes/recent.html
- https://docs.allauth.org/en/latest/idp/openid-connect/configuration.html
- https://docs.allauth.org/en/latest/idp/openid-connect/clients.html
- https://docs.allauth.org/en/latest/headless/introduction.html
- https://docs.allauth.org/en/latest/headless/token-strategies/session-tokens.html
- https://docs.allauth.org/en/latest/account/configuration.html
- https://docs.allauth.org/en/latest/socialaccount/configuration.html
- https://docs.allauth.org/en/latest/mfa/introduction.html
- https://django-oauth-toolkit.readthedocs.io/en/latest/ (contingency only)
- https://www.rfc-editor.org/rfc/rfc9700 (OAuth security BCP)
