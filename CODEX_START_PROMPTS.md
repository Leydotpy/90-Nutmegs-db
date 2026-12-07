# Start prompts

## First run — DJ-00
```text
On rewrite/django-greenfield (verify branch, preserve all existing work), read the greenfield AGENTS.md, ORCHESTRATOR.md, IMPLEMENTATION_TRACKER.md, architecture and DJ-00 brief. Inspect the approved legacy checkpoint and main; pin exact refs, audit legacy source and original master/specification, map every SF concern to new requirements, data, APIs and external boundaries. This is a greenfield Django rewrite, not continuation of SF-06. Do not modify app code, delete old files, initialise a new project, merge branches, deploy, or access production data. Produce the DJ-00 evidence and review packet, update tracker to READY_FOR_REVIEW if gates pass, and stop. Report blockers honestly. Do not self-approve.
```

## Subsequent concern

Use the original brief and its scoped ecosystem guidance after the human names the concern to start. For DJ-06, the resume prompt preserves the existing identity acceptance gate and the qualified issuer profile. [Effective amendment](docs/ecosystem-amendments/2026-12-06/README.md) · [DJ-06 resume prompt](docs/ecosystem-amendments/2026-12-06/source/packs/greenfield/START_PROMPT.md)

```text
Implement only DJ-XX from this greenfield pack. Verify all listed dependencies are human APPROVED. Read its full brief, governing instructions and mapped original master sections. Preserve approved decisions and user changes. Implement fresh code against agreed contracts, add tests and document migrations, limitations and rollback. Run applicable quality gates. Update tracker and submit review packet; stop at READY_FOR_REVIEW. Do not self-approve or begin another concern.
```

## Approve after review
```text
I approve DJ-XX based on the reviewed evidence. Record my approval with date and reference in the greenfield tracker, update newly eligible tasks, and report the next recommended task. Do not implement it unless instructed.
```

## Native identity amendment
During DJ-00 treat Clerk as historical only; record original identity behaviors and migration evidence, not Clerk implementation requirements. DJ-01 approves native identity ADRs and DJ-02 bootstraps AUTH_USER_MODEL before first migration. Execute DJ-06A–H one eligible concern at a time; DJ-06 is the integrated acceptance gate. Read `docs/IDENTITY_ARCHITECTURE.md` and `contracts/IDENTITY_CLIENT_CONTRACT.md`. Do not install or qualify external identity providers prematurely; DJ-06D owns local issuer qualification and DJ-24 owns real provider tests.
