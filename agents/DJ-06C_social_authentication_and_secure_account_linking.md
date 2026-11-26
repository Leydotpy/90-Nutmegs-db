# DJ-06C — Social authentication and secure account linking

**Prerequisites:** DJ-06B (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Use allauth socialaccount adapters; initial providers Google and Apple, Facebook optional by approved ADR. Register provider apps centrally per environment; secrets server-side. Map stable provider namespace + subject, not email, to canonical users. Validate state, callback, issuer/audience/signature/nonce and provider verification as applicable using library; require explicit authenticated reauthentication to link or unlink, reject collisions and avoid automatic email-based linking/login. Do not assume Apple relay addresses or missing email can be matched; guide user through verification/recovery. Protect against unlinking the last viable recovery method; enforce provider token minimization, encryption if storage is justified, and no provider token in browser/localStorage. Separate new-account flow from linking; handle cancellation, consent denial and provider downtime. Document callback and provider registration checklist for all three apps; real credentials not required for fixture tests.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Test new and repeat social sign-in, same email from different subject, unverified/missing email, Apple relay, duplicate concurrent link, CSRF/state/nonce rejection, callback allowlist, unlink last method, provider outage, account takeover attempt and cross-client separation. Real provider sandbox tests deferred explicitly to DJ-24.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
