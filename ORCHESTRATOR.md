# Execution protocol

Allowed states: READY, NOT_STARTED, IN_PROGRESS, BLOCKED, READY_FOR_REVIEW, APPROVED, DEFERRED, SUPERSEDED. Only human reviewer grants APPROVED or accepts deferral/supersession. READY requires all listed dependencies APPROVED. READY_FOR_REVIEW does not unlock dependencies. Initially DJ-00 alone is READY.

## Workflow
- Before starting, read active concern and mapped source material; inspect branch, worktree, installed dependencies, test baseline and tracker. Set start date, base commit and state; identify user changes.
- Plan small scope, describe ownership and contracts. Stop on conflicts with approved ADRs, security, data or scope. Do not silently repair unrelated code.
- Use explicit services, constraints, migration and contract tests. Update docs, schema and compatibility evidence in same scope. Run `git diff --check` and relevant quality gates; never claim a skipped command succeeded.
- Record review packet in tracker (or link immutable evidence): scope, files, decisions, acceptance criterion evidence, commands/results, migrations, compatibility, security/privacy, failure/rollback and next eligible tasks.
- Mark READY_FOR_REVIEW and stop. Await human approval. If rejected, return to IN_PROGRESS or BLOCKED with rationale. Once approved, compute newly eligible concerns from dependencies.

## Parallelism
Default sequential. Explicitly authorised parallel work requires separate branches/worktrees, non-overlapping owners, stable approved contracts and one integration reviewer. Never run parallel migrations against shared DB. Resolve dependency conflicts before merging. Each concern keeps its own approval. DJ-22 is a gate, not permission to implement all subconcerns at once.

## Ecosystem amendments

At concern intake, read the amendment in the pending DJ brief and verify its dependencies against the current tracker. GF-A references attach to existing work. G0–G8 name evidence supplied by the relevant owners. Use an approved local port for contract-scoped work and reserve real service evidence for the applicable integration or release gate. Record a missing guarantee, the affected capability and its owner. A proposed contract extension requires separate owner and human review with compatibility and rollback evidence. Keep prior approvals and original evidence at their recorded commits. [Concern mapping and gate rules](docs/ecosystem-amendments/2026-12-06/README.md)

## Blockers
Record missing dependency/provider/version, impact, evidence and next action. Continue an independent eligible concern only when authorised. Fakes can satisfy development tests, not live integration gates. DJ-24 requires real services; DJ-26 requires release approval and all mandatory gates. Do not create placeholder implementations that silently succeed.

## Identity-specific sequencing
DJ-02 owns minimal custom user bootstrap; DJ-06A must not replace that initial model or create a second user table. DJ-06 is the acceptance gate for DJ-06A–H; none may self-approve. DJ-06D must block on unqualified issuer capability and obtain an ADR before any substitute. Do not start dependent domains until DJ-06 is APPROVED. DJ-24/26 are the real provider and release gates.
