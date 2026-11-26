# DJ-06F — Multi-application SSO and Next.js BFF contracts

**Prerequisites:** DJ-06C, DJ-06D, DJ-06E (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Specify three distinct Next.js confidential clients with server-side token exchange, encrypted or protected server session store, per-host Secure/HttpOnly cookies and CSRF defenses; no wildcard cookie or persistent browser bearer/refresh tokens. Central branded auth UI can use allauth browser pages or same-origin headless endpoints; central IdP session drives SSO without sharing RP cookies. Document routes and flows for sign-in, callback, refresh, sign-out local/global, registration, recovery, social linking, session listing and step-up. Bind OAuth transaction to app, state/nonce/PKCE and intended return path; serialize refresh per session; reject external return URLs. Browser calls own BFF; BFF calls Django REST with accepted access token. Implement Django-facing contracts, example request/response fixtures and a minimal three-client test harness, not full external frontend apps. Define guest identity merge port, verified user binding and idempotent session rotation; library/queue merge implementation belongs to DJ-15. Publish frontend integration notes for existing listener/studio/admin packs; do not modify their repos without permission.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Three independent clients can authenticate the same immutable user; listener-to-studio SSO without second registration; local logout preserves intended other sessions; global logout and revocation meet documented bounds; token/cookie isolation, no browser secrets, state/nonce/PKCE/CSRF, malicious return path and concurrent refresh tests. Admin access still requires DJ-06G. Demonstrate harness against real local OIDC issuer, not merely mocked tokens.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
