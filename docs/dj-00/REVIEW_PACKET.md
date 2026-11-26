# DJ-00 review packet

**READY_FOR_REVIEW · 26 November 2026.** DJ-00 has no prerequisites. The requested decision is whether the pinned historical source, reconciled product scope, proposed ownership and later verification gates are suitable inputs to DJ-01. The human approval entry remains open in the [implementation tracker](../../IMPLEMENTATION_TRACKER.md).

| Review item | Result |
|---|---|
| Historical base | `9c7c94e595c127f035e5a5a5043f5e22df627bf6`, explicitly approved through SF-06. The original repository remains at its starting local tip. |
| Result | Local working-tree review on `rewrite/django-greenfield` in an isolated clone. No result commit, remote publication, merge or deployment. |
| Files and ownership | The 59-file v1.1 control pack is installed. Only its tracker carries execution updates. DJ-00 evidence lives under `docs/dj-00/`. The two Python scripts here are offline audit tools. |
| Runtime impact | No target Django project, migrations, ETL, application changes, schema changes, external calls to product services or live data access. Historical runtime tests were run against a disposable archive. |
| Approval boundary | The sole next eligible concern after human approval would be DJ-01. All 40 successors remain NOT_STARTED. |

## Acceptance evidence

| DJ-00 criterion | Evidence / reviewer decision |
|---|---|
| Account for all 46 SF concerns and original requirements | 606 concern-specific scope, boundary and acceptance bullets linked to their verbatim pinned sources. 733 master headings and 5,759 source units cover all 9,864 master lines, including examples and non-normative material. Each register identifies disposition and owning DJ concern. [Requirements and decisions](REQUIREMENTS.md) |
| Pin immutable references and account for divergence/local work | Four remote tips, both divergence comparisons, common base, changes on the other side, original worktree, unavailable later local patches and checksum discrepancy recorded. [Repository audit](AUDIT.md) |
| Inventory domains and external dependencies | 47 registrations, 107 models, 110 disk migrations, 174 non-admin resolver leaves, tasks, receivers, provider operations and frontend evidence. Routes and data map to a canonical writer, consumer, compatibility obligation and failure gate. [Domain matrix](DOMAIN-MATRIX.md) · [Risk register](RISKS.md) |
| Characterize behavior, known failures and identity | Eight synthetic HTTP examples and corresponding data crosswalk, plus independent observations of defective behavior. Replayed captures compare byte for byte. Six explicit master Clerk references reconciled. Candidate issuer, export and three-client assumptions recorded. [Behavior and failure evidence](AUDIT.md#supported-behavior-and-observed-failures) · [Identity](DOMAIN-MATRIX.md#identity-reconciliation-and-migration-feasibility) |
| Establish a clean branch and rollback boundary | Historic refs and application tree retained. Future target `src/` and independent DB reserved. The packet can be withdrawn by setting DJ-00 back to IN_PROGRESS and revising documents. No application or data rollback is needed. |
| Human approves target scope | **Pending human review.** Approval of the earlier SF implementation and selection of the v1.1 identity direction do not approve this concern. |

## Commands and measured results

The reference commands ran in an archive of the pinned commit using a temporary locked environment. Audit script commands ran from the rewrite root. `PY` below denotes the archive's locked interpreter.

| Command or check | Result |
|---|---|
| `git status --short --branch`, `git worktree list`, `git ls-remote --heads origin`, `git rev-list --left-right --count`, `git merge-base`, `git diff` | Exit 0. Approved is ahead two and behind one against each comparison tip. 190 approved-side paths differ from the merge base. |
| `sha256sum` on ZIP and master, `git show <ref>:docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md` streamed into `sha256sum` on all four refs | Exit 0. The four Git revisions agree. Their digest differs from the historical sidecar. Values and consequences appear in the audit. |
| `uv sync --python 3.14 --locked --extra dev` | Exit 0 with Python 3.14.8. Package installation used the pinned legacy lock. |
| `$PY app/manage.py check --settings=conf.settings.test` | Exit 0. No issues. |
| `$PY app/manage.py test --settings=conf.settings.test` | Exit 0. **407 tests passed in 93.432 s**. In-memory SQLite, locmem cache and eager tasks. |
| `$PY app/manage.py test conf.test_login_identity --settings=conf.settings.test` | Exit 0. Four tests passed, including the real Django session rotation and guest-queue handoff. These four also appear in the full suite. |
| `$PY app/manage.py makemigrations --check --dry-run --settings=conf.settings.test` | Exit 0. No legacy model drift. |
| `$PY app/manage.py spectacular --settings=conf.settings.test --file /tmp/dj00/legacy-schema.yml --validate` | Exit 0. **84 warnings (45 unique), zero errors**. Existing warnings include operation-ID collisions. |
| `$PY docs/dj-00/capture.py ARCHIVE EMPTY_OUTPUT`, followed by `cmp` for inventory, routes, both fixtures and observations | Exit 0. Five reproduced files match. Expected legacy 500s are captured as observations. |
| `python3 docs/dj-00/verify.py --pack PACK_ZIP` | Exit 0. Checks original text/coverage, dispositions, all 46 source briefs, resolver parity, table names, synthetic relationships and pack bytes. |
| `ruff check` and `ruff format --check` on the two audit scripts, plus `mypy --follow-imports=silent --ignore-missing-imports` | Exit 0 on both files. Static typing is scoped to the audit code. |
| `git diff --check` and temporary-index `git diff --cached --check -- docs/dj-00 IMPLEMENTATION_TRACKER.md` | Exit 0 on tracked differences and the complete authored packet respectively. A default check of the entire installed pack reports 82 pre-existing Markdown hard line breaks in 41 supplied briefs. The bytes match the ZIP. |
| `git diff --exit-code HEAD -- app .github pyproject.toml uv.lock SANFOOTBALL_IMPLEMENTATION_STATUS.md docs/specifications docs/SOURCE_SECTION_MAP.md` and original checkout status | Exit 0. No application, reference, workflow or lock changes. No target source tree exists. |

**Limits.** The HTTP capture uses a mock signing boundary and synthetic authenticated principals. Login handoff uses Django's own session code. DB migrations run only in temporary in-memory databases. No target-specific CI/runtime, PostgreSQL concurrency, coverage rerun, fresh dependency/security scan, third-party provider call, browser SSO, live traffic, load or restore drill was attempted in this documentation concern. The approved SF-06 packet separately records historical coverage of 66%. No read on actual data volumes, SLA, provider availability, tenant export or deployability follows from this audit. [Assigned verification gates](RISKS.md)

## Reviewer verification

1. Compare the pinned root with remote main and work and inspect the SF ledger approval log. Confirm whether any other unpublished or deployed baseline needs to be supplied. Review both master digests and decide whether to use the pinned Git source.
2. Read the 46-row requirements table, then trace a clause using either CSV back to the exact master or SF file/line. Check Clerk at master lines 11, 230 and 1904–1924. Check the independent identity, entitlement, processing, media-plane and data migration owners.
3. Reproduce the baseline and the packet using the commands below from this rewrite checkout. The isolated environment requires Git, uv and package access or an already populated cache.

```sh
review_root="$PWD"
review_tmp=$(mktemp -d)
mkdir "$review_tmp/source"
git archive 9c7c94e595c127f035e5a5a5043f5e22df627bf6 | tar -x -C "$review_tmp/source"
export UV_PROJECT_ENVIRONMENT="$review_tmp/venv"
cd "$review_tmp/source"
uv sync --python 3.14 --locked --extra dev
PY="$review_tmp/venv/bin/python"
"$PY" app/manage.py check --settings=conf.settings.test
"$PY" app/manage.py test --settings=conf.settings.test
"$PY" app/manage.py makemigrations --check --dry-run --settings=conf.settings.test
cd "$review_root"
"$PY" docs/dj-00/capture.py "$review_tmp/source" "$review_tmp/replay"
for item in inventory.json routes.json fixtures/http.json fixtures/data.json observations.json
do
  cmp "docs/dj-00/$item" "$review_tmp/replay/$item" || exit 1
done
python3 docs/dj-00/verify.py
git diff --check
```

4. Review the 500 follow response alongside its persisted M2M change, the playback and followed-show failures, the shadowed audio method and the now-passing guest login handoff. The synthetic rows and reserved media URL can be shared safely. Review the risk register before accepting any target scope or compatibility exception.
5. Record a manual approval or return DJ-00 for corrections in the [tracker](../../IMPLEMENTATION_TRACKER.md). No downstream task is ready while this decision is pending.
