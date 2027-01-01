# DJ-13 · Billing contract and recovery

**Restricted internal v1.** The [provider port](../../src/domains/billing/provider.py) and Django services are available for review. No payment route, webhook registration, commercial OAuth scope activation, secret, production adapter or deployment is enabled. The reviewer approved [ADR 0010](../adr/0010-flutterwave-evaluation.md) and real sandbox testing on 1 January 2027. Local SDK fixtures cannot qualify a merchant.

## Trust and ownership

A server-side configuration binds one provider namespace, merchant UUID, tenant UUID (or the platform) and exact HTTPS checkout host to one adapter. The namespace must separate live and test credentials. The adapter must maintain stable, collision-free opaque mappings for provider events, customers, agreements and operations. Scope upstream identifiers to the merchant where necessary. Require each agreement to have a single intent and each real payment or reversal to have a single operation key across deliveries. Preserve those mappings during rotation and migration. A product client may choose a price and an idempotency key. It cannot set a user, provider, merchant, beneficiary, amount, order, interval or period.

| Interface | Caller and guarantees |
|---|---|
| `checkout(listener, gateway, price, key=...)` | The resource adapter must first validate the resource-bound listener access token. A new intent requires live `listener.billing` authority, an available plan and a positive price belonging to the configured tenant. Reuse a key only for the identical intent. |
| `Provider.checkout(order, timeout=...)` | Bind the alias to a verified provider customer and the immutable local price. Reuse the order UUID as an idempotency key. Return a hosted session for that same order. Keep card details exclusively with the provider. |
| `Provider.verify(body, signature)` | Authenticate the exact raw body before parsing. Return only the validated notice and signed timestamp. Reject duplicate or ambiguous fields, unsupported schema or status, unsigned metadata and legacy signature modes. Verification is local. |
| `Provider.read(notice, timeout=...)` | Perform an independent authenticated lookup of that exact event and financial operation under the configured account. Verify status, charge ID, customer, agreement, purchased price, amount, currency, period, sequence and parent payment against provider history. Echoing the expected order cannot establish any of these. |
| `receive(gateway, body, signature)` | Validate freshness, merchant, type, event and checkout. Record the verified receipt, fetch authoritative facts outside the transaction and apply them under a lock. An unauthenticated request cannot create a receipt or invoke the read service. |
| `pending`, `reconcile`, `totals` | A live stepped-up commerce operator may review only their merchant scope. Tenant owners use Studio commerce authority. Platform billing staff require the verified appointment and direct commercial permission. No self-reconciliation. The command accepts a notice and reloads authority after I/O. The operator cannot specify money or grant access. |

The port is synchronous with no internal retry loop. Pass a three-second total budget to the provider and discard late results. A real transport must enforce the deadline including authentication, DNS, retries and body reads. The caller must have database autocommit enabled. Keep the token lookup and signature checks local. Do not call an external service from a database transaction. Long-running deliveries and any subsequent asynchronous publication require the approved DJ-05 infrastructure and a reviewed event type.

## Checkout and callbacks

1. Reserve against the current user and locked product. Allow five new checkout keys per user in a rolling fifteen minutes. Keep the key on an ambiguous failure. The provider must support exactly one externally effective operation with that reference. An expired or conflicting key fails. Reconcile uncertain money before creating a replacement.
2. Return a matching short-lived hosted capability only after rechecking the listener and price. Use an approved HTTPS origin, private no-store responses and no-referrer policy. Never log the URL or trust a browser redirect. No checkout step grants access.
3. For callbacks require a nonempty body of at most 65,536 bytes and one signature of at most 512 characters. Require a signed timestamp within five minutes of the server clock in either direction. The incoming adapter must also bound reads, reject duplicate signature headers, rate-limit by verified merchant and enforce a supported media type. Reconcile late deliveries by authenticated lookup.
4. Preserve `unique(provider, external_event_id)`, kind, payload SHA-256, received time, processing time, attempts, state and safe failure reason. Replays of signed receipts must match the original body digest and scope. A recovered event stores the normalized effect digest and a recovery flag because no webhook body was used. Its later signed notification cannot reapply the fact.
5. Commit intake before remote I/O. Serialize effects by checkout and lock the receipt. Demand an unbroken sequence starting at one across ledger operations. Require agreement continuity. Deduplicate separately by provider operation and the normalized effect fingerprint. Never substitute timestamps or delivery order for missing monetary history.
6. Apply a ledger row and any [commerce period](../../src/domains/commerce/memberships.py) in one savepoint. Commerce owns the subscription, its own consecutive version, its period audit and [all access decisions](../dj-12/ACCESS.md). A financial adjustment can have no period effect. Billing never writes a parallel access flag. No ad impression, playback, sponsor cue or media event is a billing input.

## Lifecycle and money

Amounts use integer minor units and the approved [currency exponents](../dj-12/ACCESS.md#products-and-operators). Require an exact decimal conversion at the provider boundary. Reject floats, fractional minor units, currency changes and amounts inconsistent with the purchased price. A full payment is positive. A reversal arrives as a positive magnitude and posts as a negative amount. Nonfinancial events post zero. Refunds and chargebacks reference their original charge within the same agreement. Never net currencies together.

| Confirmed fact | Local consequence |
|---|---|
| Trial and payment | Only a verified initial trial can create trial access. A verified full payment activates a period. Renewal must extend the paid end. A failed initial payment remains pending. |
| Failed renewal | Preserve the paid period. Hold premature failures for reconciliation. After the end, allow only explicit verified grace and only until its exclusive deadline. |
| Cancellation | Immediate cancellation closes the source. Scheduled cancellation preserves the paid-through period. Verified resumption clears the schedule. Expiration waits for the period and any grace to end. |
| Reactivation, upgrade or downgrade | A terminal source stays closed. Use a new hosted order, agreement and original immutable price for the new term. Require confirmation of the previous closure for a replacement. Automatic proration and atomic provider-side plan changes remain unqualified. |
| Refund or chargeback | A partial refund preserves access. A full cumulative refund or a chargeback on the current payment closes that source. A reversal of an older payment cannot close a later paid period. Reject over-refunds and unrelated payments. Preserve independent grants. |

## Operator procedure

- List unresolved receipts by `pending(operator, merchant, after=..., limit=...)`. Use the last returned event UUID as an exclusive cursor. Default 20, maximum 50. Rescan from the start after a pass. A process interruption can leave `received`. A timeout, mismatch, gap or transition conflict leaves `held`. Automatic replays return the saved state.
- Inspect merchant history through the approved provider channel. Recover missing operations in ascending sequence using `reconcile(operator, gateway, notice)`. Confirm each reference and account. A missing delivery requires an authenticated read before its event key can be reserved. Recheck the held event afterwards. A changed effect or unsupported provider history requires investigation. Never bypass this check by editing membership or ledger rows.
- Compare `totals(operator, merchant)` with provider statements per currency. The result contains the count and signed net of nonzero entries. Retain evidence of differences and disposition. These are operational settlement totals. Commercial dashboards remain with their product owner.
- Restrict ledger, identity mappings and operator receipts. Keep raw bodies, provider responses, secrets, PAN, CVV, signature values, redirect URLs and error text out of storage and telemetry. Audit denials with a fixed code. Before activation agree statutory retention by jurisdiction, legal holds, operator access monitoring, finance-safe account erasure, key rotation, failure alerting and rate controls. Follow [ADR 0004](../adr/0004-data-lifecycle.md).

## Real sandbox handoff

Run the isolated script only from the reviewed commit. The default command exercises the pinned SDK against fixtures. For read-only comparison use a dedicated protected test runner, a short-lived sandbox-only access token and a known sandbox charge from provider-hosted consent. Inject `DJ13_SANDBOX_ACCESS_TOKEN`, `DJ13_CHARGE`, `DJ13_REFERENCE`, `DJ13_MERCHANT`, `DJ13_CUSTOMER` and `DJ13_KOBO` through the runner's secret store. Do not pass values in shell arguments, logs, issues or chat.

```sh
cd src
uv run --no-project scripts/qualify_flutterwave.py
uv run --no-project scripts/qualify_flutterwave.py --sandbox
```

### Running the approved comparison on GitHub

The [dedicated job](../../.github/workflows/flutterwave-sandbox.yml) checks out the tested evaluator at `90b7bbb52e5428f8b9b3e0e5936c40cefe400837`. It runs the four isolated tests without credentials. Its final step checks for all six inputs before running the SDK in an offline uv environment. This restricts package resolution. The approved HTTPS charge read still requires network access.

Configure all six variables above as environment secrets in `flutterwave-sandbox` for the rewrite branch. Restrict environment access to the intended testers. Use provider-issued sandbox identifiers and a short-lived sandbox token. The expected amount is an integer number of kobo. Re-run the failed job on the reviewed revision after provisioning the inputs. For a later run outside the GitHub retry window use the protected runner commands above. Never substitute production credentials.

The [first authorized run](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53202345174) completed the four local SDK tests. The final step exited 1 with incomplete sandbox inputs before it could contact Flutterwave. The real charge and broader merchant reconciliation remain unverified.

The optional mode allows a single SDK GET for an existing NGN charge at `developersandbox-api.flutterwave.com`. It disables retries, redirects and environment proxies. Missing inputs and unexpected account, ID, customer, amount representation, reference, currency or status fail closed. The script checks a candidate response shape. Verify it against provider evidence. It neither creates a payment nor writes Django data.

Full qualification additionally needs a reviewed adapter, verified provider-hosted checkout, actual signed callbacks, readback under the expected merchant, negative account tests, duplicate and late recovery, cancellation, renewal, refund and dispute evidence, and ledger-to-statement reconciliation. Record pinned versions and redacted counts and outcomes in the [review packet](REVIEW_PACKET.md). Preserve separate DJ-24, DJ-25 and DJ-26 gates.
