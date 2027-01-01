# ADR 0010 · Evaluate Flutterwave v4 for DJ-13

**Approved by the reviewer on 1 January 2027.** The reviewer authorized real Flutterwave v4 sandbox qualification using the existing SDK. This approval covers the isolated evaluation decision. Actual merchant verification, runtime wiring and production activation remain separate gates. This local decision is independent of EC-ADR-10 and has no effect on the ecosystem proposals.

## Context

[DJ-13](../../agents/DJ-13_billing_and_payment_integration.md) needs authenticated, merchant-scoped payment history and a real sandbox rehearsal. The approved commerce boundary accepts verified periods with a stable source, evidence and sequence. The current runtime has no payment provider. A separate [payment service](https://github.com/Leydotpy/django-payment-web) illustrates tokenized charges with the same SDK. Its authentication, consent records, payment authority and queues have no standing in 90Nutmegs.

## Evidence and gaps

The reviewed [Python SDK 0.1.0](https://github.com/Leydotpy/flutterwave_sdk/tree/be862f8fb70875f999d7868cbd7b20fa14535e65) describes itself as unofficial. The [isolated evaluation](../../src/scripts/qualify_flutterwave.py) uses that exact revision. Its default network transport is replaced with an in-memory HTTP fixture for the tests.

| SDK surface | What the application must supply |
|---|---|
| `Webhook.construct_event` and `verify_signature` verify raw HMAC-SHA256 bytes. Legacy comparison is optional. | Disable legacy verification. Verify signed time, account, environment, resource, event ID and allowed event type. Establish whether real retries re-sign or change the envelope. |
| `RequestOptions` accepts alphanumeric idempotency keys. Charge creation accepts a customer, payment method, currency, reference and decimal amount. Retrieval and listing by reference exist. | Demonstrate provider-hosted consent and stable session retry. Never use SDK card or PIN operations. Confirm idempotency lifetime, ambiguous failures and exact conversion. |
| `v4.verification.verify_charge` compares status, reference, amount and currency. The result carries the requested ID. The transport decodes JSON through the HTTP response. | Compare returned charge ID and customer independently. Establish authenticated merchant ownership. Reject missing links, unsafe float conversion and unqualified status aliases. Confirm the real response schema. |
| Refund retrieval and a generic chargeback service are present. The reviewed v4 service list lacks a first-class hosted subscription lifecycle. | Verify orders, agreement changes, partial reversals, disputes, authoritative history, signed retries and ordering. A callback arrival time cannot establish a subscription sequence. |
| Instance-level environment, HTTP client and retry settings are available. | Pin endpoints and egress, impose a total request deadline, handle throttling and ambiguous responses, bound response sizes and keep diagnostics private. Qualify credential rotation and separation of sandbox and live accounts. |

## Decision

Keep the v1 billing port independent. Evaluate Flutterwave in isolation with the pinned SDK and a dedicated sandbox merchant. Adopt it only after human ratification and demonstrated support for the [billing contract](../dj-13/BILLING.md). A read-only NGN comparison can establish one component of reconciliation. The live sandbox must also establish the full sequence, webhook authenticity and recovery before DJ-13 can close.

If native hosted subscriptions or a trustworthy ordering guarantee are unavailable, document the observed limitation and return for a decision on a supported flow or another provider. Avoid inventing endpoints, ordering events by delivery time or building an additional billing system. An external payment service would need a separately reviewed ownership and trust boundary. Neither switching provider nor introducing credentials is part of the local changes.

## Failure and rollback

The evaluator is outside all runtime images and has its own script dependencies. Removing the evaluation requires no Django data change. Leave the provider disconnected, retain receipts and reconcile any already settled money under the original account. Never retry an uncertain charge with a different reference. [Verification, open gates and rollback](../dj-13/REVIEW_PACKET.md)
