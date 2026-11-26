# DJ-06A — Canonical user and Django Auth foundation

**Prerequisites:** DJ-02, DJ-03 (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Validate the DJ-02 bootstrap custom user model and initial migration; extend through additive migrations only. Use AUTH_USER_MODEL, Django auth/password hashers and managers; no second user table or Clerk runtime. Use immutable public UUID, normalized email and database-enforced uniqueness per approved email policy; do not use email as subject or silently normalize provider-specific aliases. Keep account status, display/profile preferences and staff eligibility distinct; use Django groups/permissions for platform permissions and explicit domain policies for team/tenant access. Implement account lookup, activation/suspension transitions, fixture factories and explicit audit boundary. Establish stable OIDC subject mapping (issuer + immutable sub) with documented library behavior; social provider identifiers belong to allauth SocialAccount, not the primary key. Keep authentication data out of public serializers.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Fresh PostgreSQL migration and upgrade from bootstrap succeed; concurrent duplicate signup/identity insertion cannot create two users; user UUID survives email changes; disabled users denied; no privilege derived from email or self-editable attributes; no second user model; no Clerk runtime dependency. Verify Django admin and FK swappability.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
