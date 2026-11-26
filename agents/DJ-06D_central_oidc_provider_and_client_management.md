# DJ-06D — Central OpenID Connect provider and OAuth client management

**Prerequisites:** DJ-06B, DJ-04 (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Qualify pinned patched django-allauth OIDC provider (allauth.idp.oidc) as sole end-user token authority; verify exact installed documentation and security advisories. Configure canonical HTTPS issuer, discovery, JWKS, static registered confidential clients for listener/studio/admin, exact redirect/post-logout URI allowlists, allowed scopes/grants, authorization code + mandatory S256 PKCE, state and nonce; no implicit/password grant or dynamic registration. Explicit API resource/audience and client binding: choose opaque token validation via supported local library or narrowly authorized introspection, or JWT via verified claims plus revocation controls; document decision and validate it empirically. Never accept ID tokens, social provider tokens or headless session tokens as API bearer credentials. Set short access/ID token lifetimes, finite refresh lifetime, rotation, replay handling and absolute session cap. Verify issuer, subject, intended resource, authorized client, token purpose, scopes, expiry, revocation and live local user status. Configure signing key rotation with overlap and emergency revocation; use key secrets outside repository. Verify allauth capabilities; if mandatory gates cannot be met, BLOCKED and propose ADR for Django OAuth Toolkit as replacement OIDC issuer (retain allauth account/social/MFA), never deploy two competing issuers. Keep client credentials grant disabled for user clients; machine identities separate.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Runnable qualification harness proves discovery and JWKS, exact redirect matching, missing/plain/wrong verifier rejection, code single-use and race handling, state/nonce validation by RP, invalid issuer/audience/client/type/expiry/signature, ID token rejection, refresh rotation/replay and finite expiry, scope downgrade, revocation and logout redirect restrictions, key overlap/retirement, wrong-client token denied, disabled user denied. Record tested package version, docs, commands and unsupported features; do not assert standards compliance based on documentation alone.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
