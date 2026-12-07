# GF-A5 — LivePublication and Media Control integration

**Target:** Leydotpy/90-Nutmegs-db @ rewrite/django-greenfield. **Prerequisites:** Original DJ-21 prerequisites; existing approved v1 and reviewed extensions. **Trace:** DJ-21, DJ-22F; T02/T07/T18/T25.
**Mode:** Additive overlay; existing DJ IDs and tracker control; read pack AGENTS and the actual original task(s) at pinned repo ref. No approval is implied.

## Work instructions
Implement editorial LivePublication, stable broadcast IDs, auth/entitlement policies, command adapter, idempotent operation acceptance, broadcast projection/sequence gaps, HLS descriptor, contributor grant, recording-to-one-draft workflow. Media Control owns actual scene/session/pipeline state. Keep preview/backstage out of public access.

## Acceptance evidence
Contract fake tests for denied roles, stale event, timeout/unknown outcome and retry, recording duplicates, tombstones, draft selection, no Janus handling. Real services not claimed.

## Required handoff
DJ-21 review packet, DJ-22F integration requirements and G6 evidence request; no blanket block on unbuilt Rust.
Provide exact tests/results, baseline and candidate revisions, security/compatibility impact, remaining dependencies, rollback and review packet. Do not start another task or mutate another repo; cross-owner requests are contract/evidence handoffs. If required evidence is absent, record BLOCKED for this scope; continue other eligible work only under existing human approval rules.
