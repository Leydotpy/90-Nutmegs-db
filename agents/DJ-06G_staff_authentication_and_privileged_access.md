# DJ-06G — Staff authentication and privileged access controls

**Prerequisites:** DJ-06E, DJ-06F (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Restrict admin client to explicitly provisioned staff, no public signup, no social login as sole staff factor. Enforce client/resource and scope checks plus live Django staff permission, current account state and verified recent MFA assurance; never trust client role or unverified amr/acr. Qualify how issuer represents auth_time/assurance and how API binds it to token/session; if unsupported, use approved server-side assurance record or block, not fabricated claims. Prefer phishing-resistant passkeys for staff; require MFA, shorter idle/absolute lifetime and step-up for role grants, billing, exports, moderation overrides and destructive actions. Creator team memberships belong to DJ-11, with sensitive-action step-up contract. Implement least privilege permission matrix, explicit audited provisioning/deprovisioning, emergency break-glass procedure and restricted Django admin; dual approval for high-risk operations where later domain supports it. Do not implement full creator/admin UIs.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Ordinary listener cannot authenticate into restricted admin client or access privileged API; studio/listener tokens rejected at admin endpoints; no self-promotion, tenant escalation or bypass via Django admin, stale role or stale MFA; staff removal takes effect immediately for protected requests; reauthentication and audit evidence proven; break-glass tested in nonproduction.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
