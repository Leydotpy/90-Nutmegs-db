# 90nutmegs | Django greenfield rewrite agent pack

Version 1.1 · 26 November 2026 · repository: `Leydotpy/90-Nutmegs-db`

**Purpose:** create a clean Django/DRF business control plane, preserving product requirements and migration compatibility without inheriting the legacy implementation. The independent media, transcription, AI, recommendation and real-time services are separate projects. This pack does not implement them or write application code.

## Using the installed pack

Resume this repository from its current greenfield checkpoint and read the live tracker. The original installation procedure below records how v1.1 was established. Apply later amendments as scoped documentation changes. Approval of an amendment and authorization to start a DJ concern are separate decisions. [Ecosystem amendment v2.0](docs/ecosystem-amendments/2026-12-06/README.md) · [Implementation tracker](IMPLEMENTATION_TRACKER.md)

## Original v1.1 installation
1. Verify the current repository and any unpublished work. Fetch Git refs. Preserve the approved historical checkpoint and main; do not merge blindly. The audit found the approved branch diverged from main (2 ahead, 1 behind at the time of audit); recheck locally. The suggested initial base is the approved checkpoint, **as a historical reference, not code to build upon**.
2. Create a separate worktree/branch after verifying it does not already exist. Example (run from repository; do not use if branch/worktree already exists):
   ```sh
   git status --short
   git fetch origin
   git rev-parse origin/codex/approved-sf00-sf06
   git worktree add -b rewrite/django-greenfield ../90nutmegs-greenfield origin/codex/approved-sf00-sf06
   ```
3. Copy the **contents** of this pack to the new worktree root, after inspecting path conflicts. The new `AGENTS.md` governs the rewrite. Existing root agent and status files are historical; preserve them at the pinned old Git ref. Do not overwrite uncommitted work. Copy this README as `GREENFIELD_README.md` if the worktree already has a README. DJ-00 records source refs; DJ-02 establishes a fresh source tree and independent migration graph. No deletion during installation.
4. Use `CODEX_START_PROMPTS.md` to run DJ-00. Stop for approval before DJ-01. Do not ask the agent to implement the whole pack in one run.

## Contents
- `AGENTS.md`: concise governing rules.
- `ORCHESTRATOR.md`: dependency/approval/review process.
- `IMPLEMENTATION_TRACKER.md`: authoritative greenfield ledger.
- `CODEX_START_PROMPTS.md`: first and subsequent prompts.
- `docs/ARCHITECTURE.md`, `docs/TRACEABILITY.md`, `docs/DEPENDENCY_MAP.md`, `docs/LEGACY_AUDIT.md`, `docs/QUALITY_GATES.md`, `docs/MIGRATION_STRATEGY.md`: scope, architecture and quality controls.
- `contracts/CONTRACT_REQUIREMENTS.md`: proposed interface design, not a published external schema.
- `agents/`: 27 numbered concerns DJ-00–DJ-26, eight DJ-06 identity subconcerns and six DJ-22 subconcerns (41 executable files total). DJ-06 and DJ-22 are acceptance gates.
- `templates/`: review and ADR templates.

## Source material
Original master: [GitHub](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md). Original concern map: [GitHub](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/SOURCE_SECTION_MAP.md). Historic approvals: [GitHub](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/SANFOOTBALL_IMPLEMENTATION_STATUS.md). These are referenced, not reproduced; DJ-00 must pin the exact commit and read the full original requirements. Existing product/security obligations remain; old implementation prescriptions that conflict with the greenfield decision do not govern.

The v1.1 archive described the initial design and starting states on 26 November. For the installed repository, use the tracker and linked review packets to establish actual approvals, tested versions and qualified capabilities. Every new external service still needs evidence at its applicable gate.

## Identity amendment (v1.1)
Django Auth + django-allauth replace Clerk as the runtime authentication stack. A single central OIDC issuer serves three independently registered Next.js BFF clients. See `docs/IDENTITY_ARCHITECTURE.md`, `contracts/IDENTITY_CLIENT_CONTRACT.md`, and DJ-06A–H. The original Clerk requirements survive only as historical migration/behavior evidence. If using this update after installing v1.0, review the diff and preserve any in-progress tracker/approval evidence; do not blindly overwrite work. No agent implementation or GitHub push is included.
