# DJ-06H — Account lifecycle, legacy Clerk migration and security audit

**Prerequisites:** DJ-06A, DJ-06C, DJ-06E, DJ-06G, DJ-05 (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Implement explicit identity lifecycle (active/suspended/deletion pending/deleted as approved), reauth for destructive requests, retention-aware deletion/anonymisation, session/grant revocation, audit events via durable outbox without secrets/PII, and downstream domain lifecycle contract. Establish legacy Clerk mapping/import design only: inventory exportable verified addresses, stable subjects, social links, user IDs, consent, memberships and historic references; no assumption passwords/hashes or provider tokens are portable. Use immutable legacy issuer+subject mapping unique to user; quarantine ambiguous collisions, never merge on email alone, require verified recovery/relink or a separately approved one-time proof migration mechanism. Preserve entitlements and creator/staff mappings only after validation, require staff reprovisioning/MFA. Do not accept Clerk tokens on greenfield APIs; any isolated migration verifier requires separate ADR, expiry and deletion. Write reversible dry-run fixture tests and reconciliation plan; actual imports/cutover in DJ-23/26. Document audit retention and recovery/escalation runbooks.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Suspension/deletion revoke local, IdP and app access according to policy; audit log redacts passwords/tokens/codes; repeated migration mapping is idempotent, collision quarantined, no email-only takeover, orphan memberships detected; existing Clerk credentials not silently migrated; rollback and recovery runbooks reviewed. No live source access or actual data transfer.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
