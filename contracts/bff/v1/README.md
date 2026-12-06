# Listener, Studio and Admin integration contract v1

Each Next.js app is a confidential relying party (RP). The browser navigates to the account host for sign-in and consent. Its ordinary requests go to its own backend-for-frontend (BFF). The BFF exchanges the code and calls Django server-side. An existing account session at the issuer lets the user enter another app without creating a second account or sharing a product cookie. [Executable examples](examples.json) · [Account API](../../IDENTITY_CLIENT_CONTRACT.md)

## Registration and ownership

| Pack | Client | Local host | Allowed return paths | Resource and scope |
|---|---|---|---|---|
| Listener | `90nutmegs-web` | `web.example.test` | `/`, `/library` | `/proof/web/`, `openid qualification.read` |
| Studio | `90nutmegs-studio` | `studio.example.test` | `/`, `/studio` | `/proof/studio/`, `openid qualification.read` |
| Admin | `90nutmegs-admin` | `admin.example.test` | `/`, `/admin` | `/proof/admin/`, `openid` only |

The harness gives all four HTTPS origins a disposable loopback port. Register each absolute `/auth/callback` and `/signed-out` URL exactly. Pin the issuer and resource to the same environment. The DJ-06F Admin landing page displays signed-in identity and its proof resource returns 403. DJ-06G qualifies a separate staff resource at `{issuer}/api/v1/staff/`. Its Admin registration supports scoped access after a reviewed appointment and recent factor reauthentication. [Staff BFF contract](../../staff/v1/README.md)

In a Next.js App Router pack, implement the routes below as server Route Handlers. Keep the client secret, OAuth library, token exchange, vault access and Django calls in server-only modules. Never pass them through a client component, server-rendered props, a public environment variable, redirect URL or browser storage. Give each pack its own secret, cookie name, session namespace, store credentials and encryption or equivalent access protection. Omit Domain on `__Host-` cookies. Set Secure, HttpOnly, SameSite=Lax and Path=/. Issue a fresh opaque cookie on login. Send `Cache-Control: no-store` on all account responses and use uncached server-side fetches for protected data. Redact Authorization, cookies, callback queries, OTPs and guest references from logs and analytics.

## Browser routes

| Route on the current app | Request and result |
|---|---|
| `GET /auth/session` | Returns `authenticated` and a synchronizer `csrf` token. A signed-in response adds the opaque `sub`, after online verification. On first visit the BFF sets an anonymous cookie. |
| `POST /auth/sign-in` | Submit an app-local form with `_csrf` and an optional exact `return_to`. A 303 navigates to the pinned issuer. The BFF stores the chosen path, state, nonce and S256 verifier under this anonymous session and client. A transaction lasts five minutes. Each app accepts only its listed destinations. |
| `GET /auth/callback` | The issuer returns exactly one each of `code`, `state` and `iss`. Consume the matching pending transaction once. Use the registered callback, client secret Basic and original verifier for the backchannel exchange. Validate the signed ID token using pinned issuer/JWKS, RS256, client audience, time and nonce. Verify the live UserInfo subject. Rotate the session and CSRF token, then 303 to the saved path. A cancellation, bad grant or invalid response leaves the browser signed out and able to start again. |
| `GET /api/proof` | The BFF presents its access token to its exact Django resource and returns the scoped result. An ID token, browser cookie or role supplied by a client cannot authorize a resource. Render controls from authorized server data. |
| `POST /auth/refresh` | Check the existing session and return the same public session shape. When renewal is due, refresh once under a session lock and atomically replace the credentials. Concurrent requests use the winning generation. |
| `POST /auth/logout` | Revoke this app's refresh family, remove its server session and expire its cookie. A successful response is `{"signed_out":true}`. Another app and the central browser session stay usable. |
| `POST /auth/logout/global` | Close the initiating app locally and 303 to the issuer logout confirmation with client ID, an exact registered return URL and one-time state. The user confirms with a central CSRF-protected POST. The issuer revokes the user's grants and central sessions. Cancelling before confirmation leaves the other apps signed in. |
| `GET /signed-out` | Match the one-time logout state to the initiating host and cookie, remove the short-lived state and report completion. The other BFFs deny their next protected request after central confirmation. |

Require the exact app Origin and the session's synchronizer token for each browser POST. JavaScript can send `X-CSRF-Token`; a top-level form can send `_csrf`. Sign-in and sign-out use top-level navigation so the central cookie is first-party. Cross-origin account fetches, external return URLs and cookie-domain wildcards are outside the contract. Use a same-origin referrer policy on form pages and suppress referrers at callbacks and redirects. After a failed callback or an expired session, show a fresh sign-in action.

## Account screens and step-up

Keep credential entry on the issuer. The qualified branded UI uses allauth's same-origin `/_allauth/browser/v1/` routes with the central CSRF proof. The issuer also supports native HTML password submission on its login page. The initial login screen retains the issuer's pending local authorization destination. Resume only the pinned issuer authorization path after the account flow succeeds. Each downstream callback still validates its own transaction. [Request fields, statuses and social setup](../../IDENTITY_CLIENT_CONTRACT.md#browser-accounts)

| User action | Central UI flow |
|---|---|
| Register or sign in | POST `auth/signup`, then `auth/email/verify`, or POST `auth/login`. Show the required pending step and return to the original authorization request after successful proof. |
| Recover access | POST `auth/password/request`, then `auth/password/reset` with the mailbox proof. Give the same request acknowledgement for known and unknown addresses. Start a new sign-in after reset. |
| Connect or unlink a social account | Collect recent account reauthentication and use the central linked-accounts flow. List connections with GET `account/providers`. Use the provider redirect with `process=connect` for linking and a CSRF-protected DELETE for unlinking. An email match grants no ownership. |
| List or end devices | GET `auth/sessions`. With recent proof, DELETE `auth/sessions` for selected device IDs, or POST `auth/sessions/end-all`. Device IDs belong to the current issuer user. |
| Enter Admin | Require an active, verified, provisioned staff account and a real explicit TOTP or user-verified passkey reauthentication on the issuer within five minutes. TOTP uses POST `auth/2fa/reauthenticate`; the passkey flow uses `auth/webauthn/reauthenticate`. After proof, resume the same pending authorization while valid or start a fresh transaction. Password or recovery-code proof is insufficient for this grant. |

## Session lifetimes and failure handling

The Listener idle/absolute maxima are seven and 30 days. Studio uses 30 minutes and 12 hours. Admin uses 15 minutes and four hours, further clipped here to the five-minute proof deadline. ID and access credentials have a five-minute ceiling, and the qualification BFF renews with 30 seconds remaining. The issuer sends the immutable family deadline. Treat a successful refresh as a new token generation within that deadline. Treat the subject as opaque and store it with the pinned issuer and the client registration.

The harness keeps each client's credentials in a separate process-private vault and serializes its requests under a per-session lock. Restarting discards those local sessions. A multi-instance BFF needs a shared protected session store, a single renewal owner and fenced atomic replacement across replicas. Keep token exchange outside database transactions. A timed-out exchange can have rotated the token. Deny use, revoke the known family with the pre-rotation reference, and require sign-in. If revocation is unavailable, deny use locally and allow an authenticated logout retry. Return 503 until revocation is confirmed. Session and API reads check the issuer online, including after server errors. The acceptance ceiling is 60 seconds from confirmed global logout to denial of subsequent authenticated API use.

| Result | Client action |
|---|---|
| 400 invalid callback, grant or return path | Discard the attempted flow. Begin again from an allowed app route. |
| 401 sign-in required | Clear stale local state and offer central sign-in. |
| 403 CSRF, assurance or resource denial | Use the correct origin and CSRF token, show the requested central step-up, or display access denied as indicated. |
| 503 issuer unavailable | Show a retryable service error. Never reveal cached privileged data or resubmit an uncertain refresh grant. |

## Listener guest handoff

The Listener server alone obtains an unguessable guest reference and keeps it with the anonymous session. After the callback proves the subject, its BFF posts that reference with the Listener resource access token to the Django proof resource. Django derives the owner from that verified credential. The wire request accepts only `guest_reference`. The server stores its digest with a seven-day lifetime, locks the row and binds it to one immutable owner. Repetition by the same owner returns the same acceptance. A different owner, expired reference, wrong client or unissued reference is denied. The callback rotates the anonymous cookie once. Studio and Admin do not issue or claim Listener references. [Port and PostgreSQL adapter](../../../src/tests/bff/guest.py)

DJ-15 owns the transactional application of this binding to queues and libraries. It must use the issued reference as a stable idempotency key, verify the owner, and record merge completion with the domain changes. DJ-24 qualifies the actual Next.js packs, durable stores, deployment registrations and live provider sandboxes. The executable Django/Python harness provides the local integration contract for those packs.
