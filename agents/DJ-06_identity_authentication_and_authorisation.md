# DJ-06 — Identity and authentication acceptance gate

**Prerequisites:** DJ-06A, DJ-06B, DJ-06C, DJ-06D, DJ-06E, DJ-06F, DJ-06G, DJ-06H (human APPROVED).  
**Historical requirements:** SF-05 and security/privacy sections; see `docs/TRACEABILITY.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
This is a gate, not an instruction to implement all subconcerns. Verify DJ-06A–H collectively satisfy `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`: canonical Django identity, allauth accounts/social/MFA/sessions, qualified single OIDC issuer, separate BFF clients, local permissions, staff assurance, lifecycle and legacy mapping. Trace all old SF-05 requirements, distinguishing superseded Clerk implementation from retained behavior. Verify bootstrap migration graph, approved ADRs, version lock, credential-free repo, auth boundaries, API resource/audience and client binding, tested logout/revocation and role enforcement. Run full local integrated three-client PostgreSQL suite; external social/email provider sandbox evidence is separately required in DJ-24, and production cutover in DJ-26. No real production readiness claim here.

## Ecosystem scope

After an explicit instruction to resume, use the approved Django Auth and allauth flows and the isolated Django OAuth Toolkit 3.4.1 issuer. Run the existing three-client, staff, MFA, revocation, rollback and legacy-fixture checks. ADRs 0008 and 0009 control issuer qualification and recovery. Media grants, a standalone identity service and Rust infrastructure are outside this gate. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A1](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A1.md)

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
All eight subconcerns approved; all mandatory local integration/security tests pass with actual installed issuer, including negative matrix and stable subject, cross-app SSO, admin step-up, refresh/revocation/logout/key rotation, concurrent provisioning, account linking, guest identity port and migration fixture reconciliation. Explicitly list outstanding external checks and their owning task. No active Clerk auth, parallel token issuer, unsupported security behavior or missing approved architecture decisions. No skipping unresolved critical gates.

## Stop condition
Record evidence and set READY_FOR_REVIEW; stop. Human approval unlocks dependent domains.
