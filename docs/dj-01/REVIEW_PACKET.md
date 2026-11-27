# DJ-01 review packet

**READY_FOR_REVIEW · validated 26 November 2026 · GitHub review handoff 27 November 2026.** DJ-01 specifies the target architecture before scaffolding. The five decision records are proposed for human acceptance. The existing v1.1 choice of Django Auth and django-allauth remains the identity direction.

| Review item | Evidence |
|---|---|
| Approved dependency | The reviewer completed DJ-00 review and instructed the programme to proceed. Its published commit is `140dcbd745e0b14d390923eccebebb32fba35466`. [DJ-00 commit](https://github.com/Leydotpy/90-Nutmegs-db/commit/140dcbd745e0b14d390923eccebebb32fba35466) |
| Base, result and scope | DJ-01 is the direct successor to that commit on `rewrite/django-greenfield`. The commit introducing this packet is the DJ-01 result. Its parent is the reviewed baseline. The changes are architecture documents, two offline verification scripts and the greenfield tracker. |
| Historical input | Approved SF-06 source `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. DJ-01 used the master sections mapped to SF-00/04/06/20, the prior requirements crosswalk, known defects and synthetic fixtures. The original package checksum discrepancy remains documented in DJ-00. [Historical source map](../SOURCE_SECTION_MAP.md) · [DJ-00 requirements](../dj-00/REQUIREMENTS.md) |
| Runtime impact | No greenfield project, application models, persistent migration, provider activation or rollout. The existing backend and approved Git references are preserved. |

## Acceptance evidence

| Criterion | Finding |
|---|---|
| One canonical owner per concept | The matrix assigns 136 named concepts to 25 contexts. Three ER diagrams cover the key relationships. Show stewardship belongs to creators, episode release to content, required-plan links and grants to commerce, settlement facts to the payment provider and their local financial ledger to billing. [Ownership and ER diagrams](DOMAIN_MODEL.md) |
| No circular domain dependencies | The declared direct-module graph sorts topologically. All 41 ER relationships resolve to an owner and have a permitted direction. Separate writer ports and application-level orchestration handle bidirectional *business* interactions. |
| Security and migration tradeoffs explicit | The identity ADR covers bootstrap, stable UUID, email uniqueness, tenant boundaries, SSO, staff/session policy, threat controls, qualification and rollback. The HTTP, data and media ADRs cover alias preservation, concurrency, retention, protected media and partial failure. |
| Decision records ready for human acceptance | Five proposals cover runtime/isolation, identity/tenancy, HTTP/versioning, data lifecycle and storage/jobs/live. A commit records the design for review. Formal acceptance is the reviewer's decision. [Architecture index](../ARCHITECTURE.md) |
| Target and legacy paths isolated | `src/` is reserved for DJ-02 with separate dependencies, import path, database, role and migration graph. The compatibility probe used an empty Django app registry and temporary PostgreSQL tables. |
| Frontend and external consequences traceable | The API ADR maps observed legacy methods to proposed replacements. The identity ADR defines three independent BFF clients; provider and media-plane adapters have explicit authority, failure and release gates. [Client migration decisions](../adr/0003-http-and-compatibility.md) · [Media operations](../adr/0005-media-and-jobs.md) |

## Validation performed

| Check | Result |
|---|---|
| `python3 docs/dj-01/verify.py` | Matrix uniqueness, dependency graph, ER reference direction, JSON examples and local document links pass. In four temporary mutations the checker rejected a duplicate writer, unknown context, dependency cycle and undeclared ER edge. |
| Upstream support policies and PyPI release metadata | Verified Python 3.14 support, Django 5.2 LTS horizon, PostgreSQL 17 maintenance and published Python/Django compatibility for the tested releases. [Version evidence](../adr/0001-runtime-and-isolation.md) |
| Isolated `uv venv`, exact release installation, `uv pip check` | CPython 3.14.8, Django 5.2.19, DRF 3.18.3, psycopg 3.3.9 and allauth 65.23.0 installed together, including OIDC, MFA and social extras. All 19 installed distributions were compatible. |
| `python docs/dj-01/check_runtime.py SOCKET --port 55439` | Real PostgreSQL 17.12, UTC. Accepted canonical Unicode email, matching-season episode and seasonless episode. Rejected noncanonical case, decomposed Unicode, duplicate email and wrong-show season. The temporary cluster used local peer auth and a private Unix socket, and shut down after the probe. |
| Mermaid 11.17.2 parser | Parsed five diagrams: service topology, three ER diagrams and the job sequence. The managed browser blocked the CLI's local-file renderer, so the local check covers diagram syntax and ER ownership. GitHub provides the rendered review view. |
| `ruff check`, `ruff format --check`, `mypy --follow-imports=silent --ignore-missing-imports` on `docs/dj-01/*.py` | Both offline verification scripts pass. Python package and renderer tools were installed only under a temporary directory. |
| `python3 docs/dj-00/verify.py` and the approved baseline pack check | All 46 SF concerns, 606 scoped bullets, 733 master sections, 5,759 source units, legacy routes/tables and synthetic relationships verified. The original pack byte comparison applies to the immutable DJ-00 commit. DJ-01 updates the architecture entry point. |
| Historical reference suite · `python app/manage.py test --settings=conf.settings.test` with the legacy locked interpreter | **407 passed in 87.040 s**, exit 0. The first run under socket restriction had one harness error when its web health check tried to bind loopback. The full rerun with socket access passed. These tests exercise SF-06 behavior. |
| Scope and whitespace | `git diff --cached --check` on the complete DJ-01 change, plus comparison to the base of `app/`, root lock/project, CI, historical SF tracker and specifications. Original checkout status is clean. |

The probe used an isolated test distribution of the actual PostgreSQL server, release 17.12, with the Maven artifact integrity checked before extraction. It did not exercise production hosting, persistent schema migrations, OIDC flows, Google/Apple, mail, payments, Cloudflare, Broka, workers or the live plane. No fake provider results were used. Normalized email and composite-FK checks demonstrate database behavior. They do not prove the target account service, full tenant policy, production load or restore. [PostgreSQL verification binary](https://repo.maven.apache.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-linux-amd64/17.12.0/)

## Reviewer verification

1. Start with the [architecture index](../ARCHITECTURE.md), the [domain matrix](DOMAIN_MODEL.md) and [native identity ADR](../adr/0002-identity-and-tenancy.md). Trace one authorized paid stream, an organization transfer and a replayed recording result back to the single writer for each record.
2. From the repository root run `python3 docs/dj-01/verify.py` and `python3 docs/dj-00/verify.py`. Review the scoped GitHub diff against `140dcbd` and the five proposed decisions. The complete file set is in that commit diff.
3. To reproduce the database probe on Linux, use PostgreSQL 17.12 client/server tools on `PATH`, uv and a non-root local account. The shell block creates its own cluster.

```sh
(
  set -eu
  umask 077
  review_tmp=$(mktemp -d)
  export UV_CACHE_DIR="$review_tmp/uv-cache"
  uv venv --python 3.14.8 "$review_tmp/venv"
  runtime="$review_tmp/venv/bin/python"
  uv pip install --python "$runtime" 'Django==5.2.19' 'djangorestframework==3.18.3' \
    'psycopg[binary]==3.3.9' 'django-allauth[idp-oidc,mfa,socialaccount]==65.23.0'
  uv pip check --python "$runtime"
  mkdir "$review_tmp/socket"
  initdb -D "$review_tmp/data" --encoding=UTF8 --locale=C --auth-local=peer --auth-host=reject
  pg_ctl -D "$review_tmp/data" -l "$review_tmp/postgres.log" \
    -o "-c listen_addresses='' -c unix_socket_directories='$review_tmp/socket' -p 55439" -w start
  trap 'pg_ctl -D "$review_tmp/data" -m fast -w stop' EXIT
  "$runtime" docs/dj-01/check_runtime.py "$review_tmp/socket" --port 55439
)
```

4. Review the proposed session, revocation, URL and data retention bounds. DJ-06D must qualify the installed issuer. DJ-23 must reconcile real exports, caller behavior and ownership. DJ-24/25/26 own actual external integration, measured operations and cutover. An incompatible candidate needs a recorded decision before substitution.

Rollback of DJ-01 requires a documentation correction or superseding ADR. It needs no database restore or application rollback. The human acceptance entry is open. DJ-02 is the next task upon instruction and approval.
