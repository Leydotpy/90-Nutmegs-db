# DJ-06E — MFA, passkeys and session lifecycle

**Prerequisites:** DJ-06B, DJ-06D (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Use allauth.mfa and usersessions plus Django sessions. Configure TOTP, recovery codes and WebAuthn/passkeys where supported. Central HTTPS auth origin/RP ID selected by ADR, consistent across clients; secure host-only cookies, session rotation, bounded idle and absolute lifetimes and session inventory. Require reauthentication before enrollment/removal, credential/email changes and recovery; store recovery codes hashed using library capabilities, rate limit challenges, prevent removal of last recovery path. Design local logout, central logout, logout-all/device revocation and compromise response; OIDC grants/tokens and RP sessions must be invalidated or rechecked independently of Django session removal. Specify bounded revocation propagation, with immediate denial for disabled users and privileged requests; test actual library session/token coupling. No custom cryptographic primitives or browser token persistence. Listener optional MFA; studio step-up for sensitive operations; admin mandatory strong MFA/step-up in DJ-06G.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Test TOTP and recovery code replay, passkey origin/RP binding and failed challenge, session fixation, idle/absolute expiration, reauth, revoked device/session, password reset and logout-all, concurrent refresh, disabled user, cookie flags and CSRF. Include actual browser/WebAuthn qualification strategy and record limits of simulated authenticators.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
