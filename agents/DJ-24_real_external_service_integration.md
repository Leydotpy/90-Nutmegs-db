# DJ-24 — Real external service integration

**Prerequisites:** DJ-22, DJ-23 (human APPROVED).  
**Historical requirements:** SF-13, SF-14, SF-15, SF-17, SF-18, SF-23, SF-40, SF-44; use `docs/TRACEABILITY.md` and the historical source-section map to retrieve mapped master sections.  
**Initial state:** NOT_STARTED (tracker governs current state).

## Objective and implementation scope
Qualify the versioned adapters against real media, transcription, AI, recommendation, live and broker services. Require external owners to supply compatible schemas, deployment identity, auth, quotas and health. Execute sandbox contract and end-to-end tests for submit/cancel/retry/result/reconciliation, storage and live handoff. Validate version negotiation and partial outages, prevent double execution during rollout. Record each service readiness independently; block if required external repos/providers unavailable.


Qualify actual enabled social providers (Google/Apple initially unless explicitly deferred), transactional email and all three real Next.js BFF integrations in sandbox/staging, including provider outages, recovery, token revocation and cross-app SSO. External frontend repos not modified without approval. Block mandatory unsupported integrations; test local issuer separately from provider credentials.

## Ecosystem scope

Pin the actual builds and test Rust/Python Broka frames, tenant and audience binding, acknowledgement after commit, redelivery, protected HLS and verified R2 recording with an independent derivative. For G6 use two real contributors, preview/on-air separation, a score, lower third, solo/duo change and sponsor cue, with continuous playback and exactly one selected Episode draft. Exercise the real three BFFs, social/email providers and other mandatory service adapters. Record advanced capabilities against their applicable G7 profile. [Ecosystem amendment](../docs/ecosystem-amendments/2026-12-06/README.md) · [GF-A6](../docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A6.md)

## Non-goals and boundaries
Work only on this concern. Do not continue the historical implementation, copy legacy migrations/apps, implement other DJ concerns early, or silently alter approved contracts. Do not build external processing services in this repository. For dependencies not yet implemented, record an explicit port or blocker only as authorised by this concern; no production fake. No live production changes. DJ-00/01 are evidence and design, not domain implementation. Any material change to accepted scope needs a reviewable ADR.

## Required deliverables
- Scoped implementation or audit/design artifacts as specified above; explicit canonical owner and interfaces.
- Updated tests/fixtures, migration and OpenAPI or contract changes where applicable; record intentional compatibility decisions.
- Evidence for each acceptance criterion, documented failure modes, security and data implications, and rollback strategy.
- Update only the greenfield implementation tracker; attach review packet using `templates/REVIEW_PACKET.md`.

## Acceptance criteria
Real service evidence per capability; no fake configured in production; signed/authenticated callbacks and replay verified; failure-mode tests; explicitly block missing integration.

Also satisfy applicable `docs/QUALITY_GATES.md`, including actual command results and explicit skipped checks. Confirm no unapproved scope expansion or legacy runtime imports. Record whether external service checks used fakes or actual providers. If a required gate cannot be met, BLOCKED rather than claiming completion.

## Stop condition
Set READY_FOR_REVIEW only when scoped gates pass, submit evidence and stop. Only the human reviewer may approve; do not start a dependent concern.
