# DJ-04 review packet

**READY_FOR_REVIEW · Shared service contracts and integration boundaries · 29 November 2026.** The human reviewer approved DJ-03 on 28 November. DJ-01, DJ-02 and DJ-03 satisfied the prerequisites. DJ-04 started from a clean rewrite branch at `655f6727769fa8752a3bacda0d5ad273f6660d62`. It is the first of two eligible concerns in programme order. [Implementation ec991b9](https://github.com/Leydotpy/90-Nutmegs-db/commit/ec991b9ed66dde55e3fd637edf12c302a15c7123) · [GitHub Actions](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46228432312)

## Deliverables and acceptance

| Criterion | Evidence |
|---|---|
| Versioned contracts and validating samples | The v1 schema, Python bindings and type stubs, independent descriptor baseline, machine-readable routing registry and ProtoJSON examples cover six event types, four bounded queries and seven storage/live commands. Django owns the control and validation code in `src/integrations/`. The schema is usable by other language toolchains. [Contract](../../contracts/v1/README.md) · [Examples](../../contracts/v1/examples) |
| Incompatible changes fail | The check regenerates Python and stubs, compares descriptors, verifies published routing metadata and compares the prior Git version when present. Executable tests reject changes to field number/type/name/JSON name/presence, enum number, oneof, RPC shape, namespace, event authority or supported profile. A future additive field survives an old binary reader, including identity matching on nested job, object and capability references. [Compatibility check](../../src/scripts/contracts.py) · [Tests](../../src/tests/test_contracts.py) |
| Test-only fakes and strict deployment | In-memory delivery, redelivery, quarantine and control fixtures run under `src/tests/`. Production and staging boot tests reject missing required adapters and attempts to load a fake by Python path. The image smoke test imports the generated contract and confirms that the fakes and compiler are absent. The default runtime has no active external integration. [Wiring](../../src/integrations/wiring.py) · [Image smoke](../../src/scripts/smoke-image.sh) |
| Owners and credentials | Each route and operation has a producer, intended consumer and scope. Tests cover cross-tenant access, wrong workload, audience, profile, request/resource binding, expired grants, retry categories and safe errors. Identity lifecycle uses the immutable domain UUID and minimal account state. Issuer qualification belongs to DJ-06D and production of lifecycle events to DJ-06H. [Registry](../../contracts/v1/registry.json) · [Credentials and provider evidence](../../contracts/v1/PROVIDERS.md) |
| Required scope | Consulted SF-03/13/15/17/18/40 through the source-section map, the shared contract and identity briefs, and the approved domain, runtime, identity, data and media ADRs. Application schema and public HTTP routes retain their DJ-03 shape. [Historical crosswalk](../TRACEABILITY.md) · [Architecture](../ARCHITECTURE.md) |

## Verification

| Command or check | Observed result |
|---|---|
| `src/scripts/check.sh` from a detached checkout of the implementation | Exit 0 with a fresh virtual environment, CPython 3.14.8, empty PostgreSQL 17.12 database and two independent Valkey 8.1.12 processes. 46 tests passed, including 19 focused contract tests. 72% total statement coverage. Ruff, mypy over 38 source files, dependency consistency, migration execution/drift, generated schema/OpenAPI checks, the hash-locked PyPI advisory scan and scoped secret scan passed. |
| `python scripts/contracts.py` with `CONTRACT_BASE_REV` set to the implementation SHA | Exit 0 compared the independent baseline, checked-in bindings, generated registry and previous-revision schema/registry comparison path. |
| `python3 docs/dj-00/verify.py`, `python3 docs/dj-01/verify.py`, `git diff --check 655f672..ec991b9` and Compose configuration validation | Each exited 0. Historical evidence and design inventories passed. |
| PostgreSQL GitHub Actions workflow | The PostgreSQL job passed the full gate, Compose validation, both production image builds and the health, dependency outage and recovery smoke test. [Run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/46228432312) |
| Isolated upstream evidence | Broka 0.0.2 delivered the binary identity example byte-for-byte inside a hex field using its explicit memory engine. Default engine discovery raised a missing-`pyev` error. The resolver rejected Broka 0.0.2 with Django 5.2.19 because the wheel requires Django ≥6.1. Pinned pycflare verified the synthetic raw-body signature and rejected changed bytes and an expired timestamp. The separate provider probe exited 0. [Probe](provider_probe.py) |

## Reviewer steps

1. Check out the implementation commit on the rewrite branch. From `src/`, install the locked environment and run the fast contract checks below. They require no external provider credentials.
2. Run the full check with the project’s disposable PostgreSQL and Valkey services. Review the hosted image smoke for production profiles, role isolation and outage recovery. [Local setup](../../src/README.md)
3. Inspect the provider evidence, the broker compatibility conflict and the status of each production port before approving DJ-04. To repeat the offline provider checks, use a fresh environment outside the application. The commands below do not contact a provider account.

~~~sh
cd src
uv sync --locked --group jobs
uv run --locked python scripts/contracts.py
uv run --locked python -m unittest tests.test_contracts
~~~

~~~sh
# From the repository root. Use an empty temporary environment for upstream libraries.
provider_env=$(mktemp -d)
uv venv --python 3.14.8 "$provider_env"
uv pip install --python "$provider_env/bin/python" 'protobuf==7.36.2' \
  'broka @ https://files.pythonhosted.org/packages/70/b3/faa2b0cb7e7dba3c134c20c7af3e159c7f0f0f6711dc47955575ef9e5b1e/broka-0.0.2-py3-none-any.whl#sha256=a361fcfb6d929328916a83ed9b1c718568ac8829aec3b76abaeab3cc0a52c781' \
  'pycflare @ git+https://github.com/Leydotpy/pycflare.git@f214c80de3843d47f0593386a60169c77e8bc801'
PYTHONPATH=src "$provider_env/bin/python" docs/dj-04/provider_probe.py
~~~

## Failure handling, data and rollback

The wire contract separates broker acceptance, worker completion and Django's transaction that verifies and applies a result. Invalid ownership, unknown critical schemas, old attempts and expired work fail closed. Only an operator with replay authority may reconcile a dead letter. Storage bytes, bearer grants, credentials, SDP/ICE and user claims stay outside durable events. Signed transfer/admission data is transient. DJ-05 owns persistence and deduplication, DJ-10 owns transactional result application and DJ-21 owns live admission and recording reconciliation.

The real Broka network transport, Cloudflare account, Janus/media plane, external processors and interactive OIDC clients were outside this verification. DJ-05 must resolve the broker package/engine conflict before enabling a transport. DJ-09/10/21 own concrete adapters, DJ-24 owns real integrations and DJ-06D owns offering OIDC to the three BFFs. DJ-04 adds no database migration, backfill or public HTTP endpoint.

For rollback before adapter activation, restore the prior DJ-03 runtime image/configuration and its lock. Database rollback has no DJ-04 step. If any downstream consumer later adopts the contract, stop new v1 production, drain or quarantine queued v1 messages and coordinate consumer rollback through the durable event owner. Retain the published schema and fixtures for existing frames.

DJ-04 awaits human approval. DJ-06A is independently READY. DJ-05 becomes eligible upon approval of DJ-04.
