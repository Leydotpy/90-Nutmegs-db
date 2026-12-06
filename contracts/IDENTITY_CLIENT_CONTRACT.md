# Identity client contract — proposed v1 (DJ-04/06D/06F)

Contract brief; no invented library endpoints or confirmed deployment. Use issuer discovery and installed allauth OpenAPI/routes; finalize in approved ADRs. Django is identity and API authority, each Next.js app is a confidential RP and BFF.

| Client ID (proposed) | Web origin (illustrative) | Authorization policy |
|---|---|---|
| 90nutmegs-web | https://90nutmegs.com | public registration, listener permissions |
| 90nutmegs-studio | https://studio.90nutmegs.com | authenticated onboarding, explicit creator membership for resources, step-up for sensitive operations |
| 90nutmegs-admin | https://admin.90nutmegs.com | provisioned staff, mandatory MFA, explicit privilege + recent assurance |

Separate secrets, callbacks, logout URLs, scopes, resource/client binding and session policies per client and environment. `auth.90nutmegs.com` is illustrative central issuer. No cross-environment cookies, wildcard callback, browser-stored API tokens or shared RP sessions. Client IDs are not permissions. Scopes (e.g. openid/profile/email plus explicitly approved application API scopes) are coarse upper bounds; domain permissions are checked for every resource. Staff role cannot be inferred from scope, email, or app selection.

## Interactive login and callback
1. Browser requests own BFF sign-in route (proposed `/auth/login`). BFF validates relative return path, stores short-lived transaction with state, nonce, PKCE verifier and intended client/issuer, and redirects to discovered authorization endpoint with S256 challenge.
2. Issuer performs allauth account/social/MFA flow at its origin. Existing central session permits SSO only if policy and assurance allow. Admin must pass explicit staff/assurance policy before grant.
3. Issuer redirects only to registered callback. BFF verifies state and transaction, exchanges one-time code server-to-server with verifier and client credentials, verifies ID token issuer/audience/nonce/signature/expiry, binds immutable sub to local session. It never sends ID token to business API.
4. BFF stores access/refresh tokens server-side under protected session ID; browser gets Secure, HttpOnly, host-only SameSite cookie and CSRF defenses. BFF redirects to validated local return path. Browser does not see client secret, tokens or codes in persistent storage/logs.
5. Browser calls same-origin BFF; BFF forwards access token to Django API. API verifies token purpose, client, intended resource, expiry, scopes, revocation, user active state and live resource policy. No client-supplied actor ID. Return 401 for absent/invalid credentials, 403 for insufficient authorization, documented step-up error for stale assurance; avoid identity enumeration.

## Browser accounts

DJ-06B exposes HTML at `/accounts/signup/`, `/accounts/login/`, `/accounts/login/code/`, `/accounts/password/reset/` and `/accounts/email/` on the configured account origin. The local issuer is `http://localhost:8010`. On a completed flow, follow the displayed HTML page or the JSON flow state. The versioned JSON prefix is `/_allauth/browser/v1/`. These routes belong to the pinned allauth browser interface, separately from the product API at `/api/v1/`. [django-allauth 65.23.0 headless routes](https://github.com/pennersr/django-allauth/blob/65.23.0/allauth/headless/account/urls.py)

| Relative endpoint | Request | Expected outcome |
|---|---|---|
| `auth/signup` | POST with `email`, `password` | 401 with a pending `verify_email` flow. |
| `auth/email/verify` | POST with `key` from the email | 200 after ownership is proved in the initiating session. |
| `auth/login` | POST with `email`, `password` | 200 with an authenticated session, or 401 when verification is pending. |
| `auth/code/request`, `auth/code/confirm` | POST with `email`, then POST with `code` | 401 with a pending login flow, then 200 on success. |
| `auth/password/request`, `auth/password/reset` | POST with `email`, then POST with `key` and new `password` | The request returns a generic 401 with a pending reset flow. Successful completion returns 401 with no pending reset and the browser signed out. |
| `auth/reauthenticate`, `account/email` | POST with `password`, then POST with the proposed `email` | 200 for a successful step. Enter the new mailbox code at `auth/email/verify`. |
| `auth/session` | GET, or DELETE to sign out | Current authentication state in `meta.is_authenticated`. |

Use same-origin cookies. Send the masked token rendered in the HTML form as `X-CSRFToken` on unsafe JSON requests. Production cookies are host-only, Secure and HttpOnly. Obtain a fresh form token after login rotates CSRF. The browser response supplies session state. The BFF’s future API credentials belong to the OIDC client contract.

A 400 includes field or code validation errors. A 401 can indicate a pending step, required reauthentication or a signed-out session. Read the flow state before showing an error. A 403 denies an origin or CSRF check. An expired or consumed challenge can return 409, including `restart_flow` when credentials changed. Start a fresh request. On a 429, wait for the published rate window. A 503 with `temporarily_unavailable` asks the client to retry later. UI copy for registration and recovery must be the same for known and unknown addresses. [Proof lifetimes and rate windows](../docs/adr/0006-browser-account-proofs.md)

## Social accounts

The central account UI offers Google and Apple when the corresponding server registration is configured. From the account origin, POST the CSRF-protected form at `/accounts/google/login/` or `/accounts/apple/login/`. The GET route shows the confirmation form. For an existing local user, open `/accounts/3rdparty/`, explicitly reauthenticate with a password and POST with `?process=connect`. The management page accepts a CSRF-protected POST to remove an owned binding. A social-only user can set a password through the verified mailbox, then reauthenticate to manage connections. [Account and recovery interface](#browser-accounts) · [Policy and error outcomes](../docs/adr/0007-upstream-social-identity.md)

The browser headless interface accepts a same-origin form POST at `/_allauth/browser/v1/auth/provider/redirect` with `provider`, `process` and `callback_url`. Use the central `/accounts/email/` destination for login and `/accounts/3rdparty/` for connection. The absolute central-origin form of either URL also works. Navigate the resulting redirect as a browser flow. `GET /_allauth/browser/v1/account/providers` lists the caller’s configured connections. `DELETE` on that endpoint takes `provider` and `account` (the listed provider subject) and requires CSRF and recent password reauthentication. Provider tokens cannot authenticate the browser or product API. Local verification/recovery guidance covers missing, unverified and colliding emails. A 400 rejects an invalid or cancelled callback, 403 requires a qualified local owner, 409 rejects a conflicting operation, 429 applies the shared rate limit and 503 allows a fresh attempt after an upstream outage.

### Provider registration checklist

1. Choose the exact central HTTPS origin for the environment and set `GREENFIELD_AUTH_ISSUER`. Register `<issuer>/accounts/google/login/callback/` as Google’s authorized redirect URI and `<issuer>/accounts/apple/login/callback/` as the Apple Services ID return URL. Register the central domain with Apple. The Apple finish path is an internal same-site redirect.
2. Set the Google web client ID and secret using `GREENFIELD_GOOGLE_CLIENT_ID` and `GREENFIELD_GOOGLE_CLIENT_SECRET`. Set `GREENFIELD_APPLE_CLIENT_ID` (one Services ID), `GREENFIELD_APPLE_TEAM_ID`, `GREENFIELD_APPLE_KEY_ID` and `GREENFIELD_APPLE_PRIVATE_KEY` (P-256 PEM). Both secret values support the corresponding `_FILE` setting. Use one secret source per value. An absent registration disables its provider. Partial or malformed configuration fails settings validation. [Server settings](../src/config/social.py)
3. Use the following ownership boundaries when configuring all three applications. Their RP callback URLs will be registered at the central issuer during DJ-06D/F. Upstream Google and Apple registrations point exclusively to the two central provider callbacks above.

| Product | Upstream registration and access |
|---|---|
| Listener | Begin public sign-in through the central account host. Keep the Listener BFF callback and session in the Listener registration. |
| Studio | Use the same central Google/Apple callbacks. The Studio BFF has its own client and session. Creator membership is checked by Studio domain policy. |
| Admin | Keep a separate confidential Admin client. Public social login provides no staff grant. Staff access requires the provisioned account and the DJ-06E/G assurance checks. |

4. For DJ-24, confirm exact callback acceptance, cancellation, key rotation and recovery against both real provider sandboxes. Exercise Apple's first consent, a repeat sign-in with missing email and delivery through its private relay. Keep sandbox, staging and production registrations separate.

## Three application BFFs

The DJ-06F contract maps the Listener, Studio and Admin Route Handlers, browser redirects, account screens, guest handoff and failure responses. A qualified, provisioned staff user can establish an identity-only Admin session after fresh issuer MFA. The Admin resource continues to deny access pending DJ-06G. [Frontend integration notes and routes](bff/v1/README.md) · [Request and response examples](bff/v1/examples.json)

## Renewal, logout and lifecycle

The DJ-06D qualification profile uses Django OAuth Toolkit 3.4.1. Discovery publishes a canonical HTTPS issuer, exact endpoints, S256 and confidential client authentication with HTTP Basic. A successful code or refresh exchange includes the private response extensions `authorization_expires_at` (UTC Unix seconds at the fixed sign-in deadline) and `refresh_expires_in` (maximum remaining idle or absolute lifetime, in seconds). The BFF keeps both server-side. The issuer enforces both limits even if the BFF loses its timestamps. Scope reduction carries forward on renewal. Access and ID tokens last at most five minutes and end by the original grant deadline. [Installed profile and reviewer checks](../docs/dj-06d/REVIEW_PACKET.md)

Listener and Studio use distinct client IDs, exact callback and logout URLs, allowed scopes and API resources. The fixture API verifies opaque access tokens against the local provider, the live account, owning client and exact resource. The issuer’s UserInfo endpoint returns the UUID subject for a valid openid-scoped credential. In the DJ-06D profile, Admin registration remains reserved pending verified staff MFA. The normal product API and account routes keep their existing contracts. [Issuer policy](../src/tests/oidc_toolkit/policy.py)

- Server-side refresh synchronized per RP session to avoid rotation races. If refresh fails or replay detected, invalidate affected session/grants per policy and require interactive login. Enforce absolute session limit independently of sliding refresh expiry. Do not blindly retry non-idempotent API requests after token refresh.
- Local sign-out: authenticated CSRF-protected request; invalidate local BFF session and relevant grant/token family; not a global sign-out by default. Global sign-out: approved central logout/revocation flow and RP session invalidation or verified bounded denial; never claim instant cross-app revocation without evidence. Redirect only to registered URLs.
- Password reset, account suspension, device removal, staff deprovision and suspected compromise invoke documented revoke/recheck behavior. Privileged APIs check live status and assurance immediately. Do not expose session tokens in events.
- Provide account/session management UI contracts at central auth origin: register, verify, recover, link/unlink social, enroll MFA/passkey, list/revoke sessions, delete account, step-up. Headless API use is allowed for these flows but not a second business token issuer.
- Guest merge: BFF rotates guest session after verified login and submits an authenticated, server-issued one-time binding reference. DJ-15 performs transactional idempotent queue/library merge with ownership checks; no arbitrary client-selected guest IDs.

The review candidate specifies lifecycle event fields, machine audiences, current account state and replay handling. [DJ-04 service contract](v1/README.md)

### Central device and factor qualification

In the DJ-06E browser profile, unsafe account operations use the central host-only session cookie, same-origin CSRF proof and recent reauthentication. Factor management and recovery-code display require explicit proof within five minutes. The server returns HTTP 401 with `reauthentication_required` for missing or stale proof and HTTP 409 with `last_recovery_path` when a removal would strand the owner. Device inventory exposes opaque-to-the-client record IDs. Device removal affects that device's originating grants. Logout-all ends the owner's central sessions and invalidates associated grants. A BFF clears its own session on local logout and must discard it when its grant is denied. The issuer and protected resource check revocation on use. Separate BFF propagation and staff assurance remain DJ-06F/G responsibilities. The test profile delivers a new recovery set once after independent proof. Later reads return only the remaining and total counts. A recovered session needs a fresh password, TOTP or verified passkey to replace codes. A replacement immediately retires all earlier codes. Product factor endpoints require a separate activation decision. [Acceptance evidence and scope](../docs/dj-06e/REVIEW_PACKET.md)

### Privileged staff access

The DJ-06G qualification profile registers the Admin client for the exact staff resource. Request `staff.read`, `staff.manage` or `staff.action` for the operation. A staff grant requires a current appointment, its live Django permission and a reviewed authenticator proved within five minutes. The issuer binds this evidence to the device and grant family. Applications use the server-side resource response for current authority. The contract defines independent approval, emergency access, deprovisioning, read-only Django admin and the boundary with Studio teams. [Platform staff access v1](staff/v1/README.md)

### Owner deletion and lifecycle events

The central browser accepts `POST /_allauth/browser/v1/account/deletion` with JSON `{}`, same-origin CSRF, its own session cookie and an explicit password, TOTP or user-verified passkey reauthentication within five minutes. HTTP 202 returns `request_id`, `state` and `due_at` and signs the owner out. The request ID is the DELETION_PENDING event ID. Clients stop serving protected data on credential denial. Each required data owner sends its own verified erasure receipt. Only a DELETED transition certifies completion. [Exact responses, recovery and event handling](../docs/dj-06h/LIFECYCLE.md)

## Minimal principal and event semantics
Internal principal: immutable local user ID, authenticated client, validated resource/scope, session/grant reference (non-secret identifier), current account status and verified authentication assurance/time when relevant. Never log token or raw upstream claims. OIDC ID token subject must map stably to local user, but do not assume format equality with UUID without verification. Userinfo exposes minimum consented profile fields. Application events carry domain user ID and event/aggregate version, not identity token, password or verification code. Machine authentication uses separate scoped credentials.

DJ-06A verified the subject hooks of installed django-allauth 65.23.0. For this user model, the public `get_user_sub(client, user)` hook emits the canonical lowercase, hyphenated UUID. Django resolves an already verified `(iss, sub)` pair by exact issuer and subject and returns only an active account. An email change or later reuse of the old address preserves the original mapping. The same subject was observed for the three client fixtures. BFFs must still treat it as opaque and keep the issuer with it. DJ-06D owns actual grants, tokens, discovery and validation across registered clients. [Configured adapter](../src/config/issuer.py) · [Installed-library probe](../src/tests/oidc_subject_probe.py)

## Required evidence and client test matrix

| Scenario | Expected result |
|---|---|
| Listener signup then studio SSO | same user, independent RP sessions; studio onboarding allowed |
| Ordinary listener attempts admin login/API | denied, no privileged grant |
| Staff with listener/studio token calls admin API | denied even if local staff |
| Staff with missing/stale MFA | denied or step-up required |
| Replayed authorization code, invalid state/nonce/verifier | denied |
| Wrong issuer/audience/client, ID/social/headless token | denied |
| Refresh replay or revoked session | fail closed according to proven policy |
| Local vs global logout | distinct, documented bounded effects |
| Same social email different subject | no automatic merge |
| Callback or return path injection | denied |
| Suspension, staff revocation | immediate API denial |
| Key rotation and JWKS overlap | existing valid tokens during overlap, retired/invalid keys denied |
| Anonymous queue merge retry | one verified merge, no cross-user leakage |

DJ-06D/06F must demonstrate real local issuer and three test clients. DJ-24 proves actual app and social/email integrations; use isolated sandbox credentials. No frontend repositories changed merely by creating this contract. Future public/native clients require separate ADR and tests.
