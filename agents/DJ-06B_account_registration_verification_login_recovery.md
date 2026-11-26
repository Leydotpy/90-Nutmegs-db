# DJ-06B — Account registration, verification, login and recovery

**Prerequisites:** DJ-06A (human APPROVED).  
**Historical requirements:** SF-05; see `docs/TRACEABILITY.md`, `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`.  
**Initial state:** NOT_STARTED.

## Objective and implementation scope
Configure allauth account and headless/browser flows, verified-email registration, email/password sign-in, password reset, email-code passwordless login where qualified, reauthentication and change-email workflow. Use framework hashing, validators, single-use expiring challenge semantics and session rotation. Use transactional email adapter with asynchronous delivery where safe, generic responses to avoid enumeration, trusted redirect allowlists and distributed throttling by account/IP with abuse-safe recovery. Central auth host owns browser sessions; headless UI is a presentation layer and does not independently mint API tokens. Define provisional login/code attempt limits, expiry and recovery policy in ADR; validate email provider sandbox later in DJ-24. Expose documented errors without leaking whether an account exists; enforce verified email before relying on it. Do not store codes/passwords in logs or event payloads.

## Non-goals and boundaries
Use maintained framework/library implementations, not custom credential hashing, OAuth protocol or WebAuthn. No other concerns early; no legacy runtime imports, production credentials, deployment or changes to other repositories. If a required library behavior is absent, document a blocker and ADR rather than bypass security. Distinguish local harness/fakes from actual provider tests.

## Required deliverables
Scoped code/configuration, tests and migrations where applicable; exact version and documented interfaces, threat/failure cases and rollback implications; update identity architecture/contracts and OpenAPI only as needed; record command results and acceptance evidence in the sole tracker with the review packet template.

## Acceptance criteria
Test registration, email verification, duplicate and mixed-case email, reset expiry/replay, code brute force/expiry/replay, change email and session fixation, generic recovery response, CSRF, redirect attacks, password hash upgrade and disabled accounts. Local email backend/fake results labelled; actual deliverability remains DJ-24.

Also satisfy applicable `docs/QUALITY_GATES.md`. If mandatory gates cannot be met, BLOCKED.

## Stop condition
Submit review packet and set READY_FOR_REVIEW only after scoped gates pass; stop. Human approval alone unlocks dependents.
