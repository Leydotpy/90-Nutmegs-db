# DJ-13 review packet · Billing and payment integration

**BLOCKED · 1 January 2027.** The local billing implementation and isolated SDK evaluation are available for review. No Flutterwave merchant has been qualified. [Proposed ADR 0010](../adr/0010-flutterwave-evaluation.md) records the requested evaluation. The required real sandbox reconciliation is outstanding. DJ-13 has no human approval.

## Baseline, scope and authority

- The reviewer approved DJ-12 at [`02cc39314586f7c9a627bfb54eabac2faf115813`](https://github.com/Leydotpy/90-Nutmegs-db/commit/02cc39314586f7c9a627bfb54eabac2faf115813). [The first commit](https://github.com/Leydotpy/90-Nutmegs-db/commit/64e0635d33467171e7ccd864374beba18d33ad3c) recorded that approval and began DJ-13 on `rewrite/django-greenfield`. DJ-05 and DJ-12 both have approval. The [tracker](../../IMPLEMENTATION_TRACKER.md) records the four other eligible concerns.
- The local result is [`90b7bbb52e5428f8b9b3e0e5936c40cefe400837`](https://github.com/Leydotpy/90-Nutmegs-db/commit/90b7bbb52e5428f8b9b3e0e5936c40cefe400837). [Compare the source changes](https://github.com/Leydotpy/90-Nutmegs-db/compare/02cc39314586f7c9a627bfb54eabac2faf115813...90b7bbb52e5428f8b9b3e0e5936c40cefe400837). The concluding documentation commit adds the packet, billing runbook, ADR proposal and tracker update.
- The cloud executor was unavailable at startup. The GitHub connector supplied immutable file contents, parent comparisons, checked non-forced branch updates and exact readback. No local worktree could be inspected or changed. GitHub Actions used clean checkouts with temporary PostgreSQL and Valkey services. The SF and amendment review branches remained pinned. No deployment, live database, historical code, external SDK repository or approved evidence changed.
- The [brief](../../agents/DJ-13_billing_and_payment_integration.md), [traceability](../TRACEABILITY.md) and [source map](../SOURCE_SECTION_MAP.md) limit historical requirements to SF-09, Part I §§17, 35.6 and §50 phase 6 at `9c7c94e595c127f035e5a5a5043f5e22df627bf6`. The [domain map](../dj-01/DOMAIN_MODEL.md), [ADR 0004](../adr/0004-data-lifecycle.md), [identity contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md) and [DJ-12 access contract](../dj-12/ACCESS.md) govern local state and authorization.

## Files and ownership

- [Billing](../../src/domains/billing/) adds the app and migration packages, `models.py`, two migrations, `provider.py`, `checkout.py`, `events.py` and `settlement.py`. The provider owns external settlement. Django billing owns the order reference, verified event inbox, linked financial effects and operator recovery receipts. A refund is a negative entry referencing a paid entry. Commerce alone advances subscription periods. Its existing policy decides actual access.
- [Settings](../../src/config/settings/base.py) register the app and [telemetry](../../src/config/telemetry.py) allows a fixed denial code. [Billing tests](../../src/tests/test_billing.py) use a test-only signed provider fixture. [Identity](../../src/tests/test_identity.py) and [isolation](../../src/tests/test_isolation.py) check new tables and graph ancestry. The [isolated SDK script](../../src/scripts/qualify_flutterwave.py) stays out of runtime dependencies and images. The standard validation script is restored byte for byte.
- The [billing contract and runbook](BILLING.md), this packet, the proposed ADR and the tracker are the documentation changes. No HTTP route, OpenAPI operation, provider configuration, DJ-04 wire change, DJ-05 event, queue or Rust dependency was added. No external caller can submit a `VerifiedPeriod` through this work.

## Acceptance evidence

| Requirement | Evidence and outcome |
|---|---|
| Hosted checkout and no card collection | Tests cover actor and price binding, authorization after I/O, retirement, retry identity, late responses, unsafe origins, quotas and absence of grants on checkout. No redirect is a decision input. Actual hosted consent is unverified. |
| Invalid signatures, freshness and replay | Exact-byte HMAC fixture, modified body, future and expired times, missing and invalid signatures, oversized bodies, unknown orders, merchant mismatch and zero IDs. Parallel duplicate delivery produces one read and one financial effect. |
| Ledger and ordered transitions | Duplicate operation IDs under distinct event IDs, cumulative refunds, over-refund refusal, chargebacks, unrelated and older payments, agreement substitution, concurrent payment and refund and separated currency totals. A missing event can be recovered before redriving a gap. |
| Policy consistency | Trial, paid conversion, renewal, failed first payment, paid-through boundaries, grace, expiry, scheduled cancellation and resumption, immediate cancellation, replacement purchases and terminal source refusal. The existing policy determines actual stream access. Failure in the commerce command rolls back the money effect. |
| Manual recovery and privacy | A process interruption leaves a discoverable receipt. Bounded pages, tenant restrictions, authority recheck, redacted timeouts, fixed denial logs, duplicate bodies and changed readbacks are exercised. No raw callback, signature, hosted URL or card data is stored. The total query is tested against a twelve-query ceiling. |
| Sandbox reconciliation | **Open.** The real SDK ran with synthetic HTTP responses. No credentialed charge lookup, provider-hosted session, real signed callback, lifecycle rehearsal or merchant statement comparison ran. |

## Validation

GitHub Actions used Ubuntu 26.04, CPython 3.14.8, uv 0.12.23, Django 5.2.20, PostgreSQL 17.12 and separate Valkey 8.1.12 cache and broker services. **406 distinct tests passed** across the application (324), issuer (17), MFA and staff (61) and isolated SDK fixtures (4). This counts the 27 billing cases once and excludes reruns. No test skips were reported. The real sandbox gate is separate and unrun. Commands below ran from `src/` and exited 0.

| Workflow and revision | Commands and results |
|---|---|
| [Application](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53176084886) · `90b7bbb` | [`./scripts/check.sh`](../../src/scripts/check.sh) with CI base `6e3537e`. Locked installs and `pip check`, Ruff format and lint, mypy for 131 source files, v1 descriptor and generated bindings, `git diff --check`, database checks, migration drift, clean migrate and migrate check, 324 tests, 88% statement coverage, OpenAPI validation and exact diff, three package audits and scoped secret scan. Billing covered 422 of 431 statements. |
| Same final run | `docker compose --profile jobs --env-file .env.example config --quiet`, [web, worker and events builds](../../.github/workflows/django-greenfield.yml), event transport import checks and `./scripts/smoke-image.sh nutmegs-greenfield:ci nutmegs-greenfield-jobs:ci`. Readiness and recovery passed. |
| [Flutterwave evaluation](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175921269) · `6e3537e` | `git -C .. diff --check 02cc39314586f7c9a627bfb54eabac2faf115813 HEAD` and `uv run --no-project scripts/qualify_flutterwave.py`. Four tests with the pinned SDK and synthetic HTTP. Exact signed bytes, rejection of legacy headers, idempotency key, read-only sandbox origin, charge and merchant checks, error and redirect denial. Full application gates also passed. |
| [Earlier standard checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175716644) · `716cc9a` | Unmodified application gate and image checks passed before tightening the isolated SDK evaluator. This and the final source differ only in that evaluator. |
| [Focused billing](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175515540) · `bb091ef` | `uv run --locked --group jobs python manage.py test tests.test_billing --noinput`. All 27 tests passed. The job also reported a separate formatting issue below. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175515557) and [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175515534) · `bb091ef` | `./scripts/check-issuer.sh` ran 4 deadline and 13 protocol tests. `./scripts/check-mfa.sh` with `controls`, `storage`, `bff`, `staff` and `lifecycle` ran 11, 10, 15, 20 and 5 tests. These path-filtered workflows ran at the last configuration change. |

### Diagnostic history

Temporary commands in `src/scripts/check.sh` produced the Django dry-run migration, Ruff diffs and focused evidence. Each of the following exploratory application jobs exited 1. The original file was restored and the final checks ran without exemptions.

- [Schema preview](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53174420641) generated the migration using `call_command("makemigrations", "billing", dry_run=True, verbosity=3)` and found model formatting changes. [Registration](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53174562582) caught an unused import.
- [Service checks](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53174933005) caught import formatting and two nullable ORM lookups. The fixes explicitly narrow the original charge reference and separate platform and tenant queries.
- [First focused run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175216817) reported one error among 24 billing tests. The mocked shared clock ran out of observations because database code also read it. The test now patches only the imported billing clock. [Expanded run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53175515540) passed the 27 billing tests and exposed two files requiring formatting. The next commit applied those formatting changes.

## Integrity, compatibility and rollback

- `billing.0001_initial` depends on `commerce.0002_guards` and the swappable user. `billing.0002_guards` protects checkout, receipt, ledger and operator history. A provider event can advance only from received or held with an incremented attempt count. Constraints retain one event identity and one operation across retries. Both migrations are additive. There is no import, production data change or legacy runtime dependency.
- Stop new checkout and callback intake before rollback. Preserve unresolved intents, merchant mappings, delivery digests and all effects. On an empty disposable database inspect `python manage.py migrate billing zero --plan`. Tests reverse and reapply the empty app and verify refusal once populated. Keep populated tables in place and roll code back with intake disabled. Resolve external money with the merchant. Use verified compensating entries for corrections.
- Follow [the security and retention procedure](BILLING.md#operator-procedure). Credentials must stay outside the repository. Retain only opaque IDs, normalized terms, hashes, times, outcome codes and required account links. Review statutory retention, erasure separation, alerting, endpoint throttling, SDK transport bounds and key rotation before enabling external traffic. DJ-23 must reconcile historical provider identifiers, status, charge and reversal links and count and amount by currency. Exclude legacy card fields.
- [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md) applies at the Django product boundary. Payment authority is independent of media execution, sponsor cues, playback and impressions. Operational reconciliation remains in billing. Reporting stays with its product owner. EC-ADR-10 through EC-ADR-19 remain proposals. DJ-24 real service qualification, DJ-25 operational checks and DJ-26 release approval remain mandatory.

## Blocker and next action

1. The reviewer chose to evaluate Flutterwave v4 using the existing SDK. Review [local ADR 0010](../adr/0010-flutterwave-evaluation.md) with the payment owner. Decide on a provider and supported hosted flow before runtime selection. The SDK alone supplies no evidence of trustworthy agreement sequencing, complete hosted subscription support or merchant identity on callbacks.
2. The payment owner must provide a dedicated sandbox through a protected runner. No accessible test charge or credential binding was available. Use [the read-only rehearsal](BILLING.md#real-sandbox-handoff) to check a known NGN charge against the merchant and customer. Resolve any response shape or precision differences against actual evidence. Keep secrets and charge details out of chat and logs.
3. Implement the reviewed provider adapter, demonstrate checkout through signed callback and independent readback, exercise failures and recovery, then reconcile actual payments and reversals per currency. Record redacted evidence before considering READY_FOR_REVIEW. Stop and reassess provider choice if the required guarantees cannot be demonstrated.

## Reviewer verification

1. Inspect the linked diff, provider protocol and tracker. Confirm the historical approvals and review references, new migrations and unchanged standard validation script. Confirm the isolated SDK script and synthetic provider cannot settle real customer orders.
2. Use a clean checkout with history, disposable PostgreSQL and Valkey, and the environment from the [application workflow](../../.github/workflows/django-greenfield.yml). Run from `src/`.

```sh
export DJANGO_SETTINGS_MODULE=config.settings.test
uv sync --locked --group jobs
uv run --locked --group jobs python manage.py test tests.test_billing --verbosity 2 --noinput
uv run --no-project scripts/qualify_flutterwave.py
CONTRACT_BASE_REV=02cc39314586f7c9a627bfb54eabac2faf115813 ./scripts/check.sh
```

3. Verify that the duplicate and crash cases produce one ledger effect, a failed membership command leaves no charge, disputed current access closes and later valid access survives reversal of an older payment. Inspect operator receipts, currency totals, strict merchant matching and rollback refusal.
4. Review the separate real sandbox requirements before accepting any production claim. No human approval of DJ-13 is recorded.

## Programme status

- **Completed and approved (21)** — DJ-00 through DJ-12 and DJ-06A through DJ-06H.
- **Blocked (1)** — DJ-13. Its approval is required by DJ-23.
- **Ready and unstarted (4)** — DJ-14, DJ-16, DJ-17 and DJ-21. DJ-14 is first in tracker order.
- **Awaiting dependencies (15)** — DJ-15, DJ-18 through DJ-20, DJ-22A through DJ-22F and DJ-22 through DJ-26.
