# Account lifecycle and erasure operations

Identity owns the account state and immutable subject UUID. PostgreSQL commits the account transition, minimal audit entry and DJ-05 outbox record together. The public browser account endpoint uses the central Django session. The issuer and three BFFs exercise the same lifecycle service in their isolated qualification profiles. [Domain service](../../src/domains/identity/lifecycle.py) · [Retention decision](../adr/0004-data-lifecycle.md)

| Transition | Who may initiate it | Effect |
|---|---|---|
| First verified active account → ACTIVE | Native confirmation, verified social signup or first verified login of an existing active account | Publish the first version once. An unverified signup reservation emits no event. Existing accounts keep their UUID, password and eligibility on upgrade. |
| ACTIVE → SUSPENDED | Existing authorized status operator | Lock the operator and target, change eligibility, invalidate central sessions, reset pending identity proofs, revoke issuer grants and retire a staff appointment. Repeating suspension has no effect. |
| SUSPENDED → ACTIVE | Authorized status operator after the support decision | Allow a fresh sign-in. Old cookies, codes, refresh families and prior staff appointments remain retired. |
| ACTIVE → DELETION_PENDING | Verified account owner after recent reauthentication | Disable sign-in and revoke access immediately. Retire credentials, upstream links, MFA and permissions. Create one case with a 30-day due date and a snapshot of required data owners. |
| DELETION_PENDING → DELETED | Erasure worker after local erasure and all required receipts | Preserve the non-login UUID tombstone. Record the final version once. Activation of a pending or completed case is rejected. |

The issuer checks eligibility and the grant family on use. Every BFF checks its own grant at the next protected request. The Django session index covers authenticated sessions, allauth staged logins and account proof references. Migration indexes existing Django-signed sessions in batches. Suspension removes matching sessions, including pending recovery on another browser. A generation change also invalidates copies of an older session across reactivation. [Session store](../../src/domains/identity/session_backend.py) · [Issuer revocation](../../src/tests/oidc_toolkit/lifecycle.py)

## Browser contract

Send `POST /_allauth/browser/v1/account/deletion` with JSON `{}`, the central host-only session cookie and Django's CSRF proof from the same origin. An explicitly reauthenticated password, TOTP or user-verified passkey must be less than five minutes old. The server derives the subject from the session. Staff and superusers must first go through the existing privileged retirement process. The owner then signs in again. An ordinary social-only account can establish a native password through the existing verified mailbox recovery flow, then sign in and reauthenticate. A lost mailbox or disputed privileged account goes through independent assisted recovery before this owner flow is used.

A successful response is HTTP 202 with `request_id`, `state` of `DELETION_PENDING` and an absolute UTC `due_at`. The response signs the browser out. A repeated call from that session returns 401. An uncertain caller can use restricted support with independent recovery and the opaque case ID. Never disclose case existence to an unverified caller. Missing or stale proof returns 401, a privileged identity or foreign origin returns 403, unexpected fields return 400, unsupported content type returns 415, and throttling returns 429. The configured deletion rate is five requests per authenticated user per minute. Account-boundary responses use private, no-store caching. [Browser handler](../../src/domains/identity/erasure_view.py) · [Client contract](../../contracts/IDENTITY_CLIENT_CONTRACT.md)

## Event and acknowledgement contract

Use the existing protobuf `identity.lifecycle.changed` v1 on the global `django.identity` → `identity.lifecycle` route. The payload contains only the lifecycle enum. The envelope supplies the immutable subject UUID, ordered per-subject version, event and correlation UUIDs, producer and time. For `DELETION_PENDING`, the event ID is the erasure request ID. The audit separately records the actor UUID for a human action. A null actor identifies system completion. Credentials, mailbox, social subject, profile, hold reasons and raw provider material stay out of both records. [Wire schema](../../contracts/proto/nutmegs/contracts/v1/services.proto) · [Dispatch, replay and DLQ](../dj-05/OPERATIONS.md)

Each owner consumes through the DJ-05 inbox, verifies the route and handles one subject/version idempotently. On suspension invalidate protected access. On pending deletion purge or irreversibly anonymize owned data and projections, verify the result and retain a restricted UUID evidence reference. Handle missing or out-of-order versions through replay. A broker acknowledgement confirms delivery only. Record an erasure receipt after verified cleanup or a verified no-data result. A scoped legal hold keeps its affected obligation open until release. For a repeated receipt use the original evidence UUID. Conflicting evidence must be reviewed.

The current required external recipients are `listener-bff`, `studio-bff` and `admin-bff`. Each owns its cookie-backed session vault and related caches. Deploying an additional data owner requires including it in the recipient manifest before it starts storing personal data. On onboarding, reconcile existing pending cases and replay completed erasures before exposing restored or newly built views. DJ-11 handles creator stewardship transfer. Commerce handles subscription/entitlement history and statutory ledger holds. Playback, library, community, clips, analytics, processors and providers own their relevant erasure work when enabled. [Approved ownership model](../dj-01/DOMAIN_MODEL.md)

## Operations, holds and escalation

Run the commands from `src/` against the same schema and issuer profile as the installation. Production operations require separate database credentials and restricted evidence storage. A receipt command authenticates its PostgreSQL role and matches it to the assigned owner. PostgreSQL also checks that role and permits a single immutable acknowledgement. For example, `nutmegs_erasure_studio_bff` can acknowledge only `studio-bff`. Each receipt role requires schema usage, SELECT and column UPDATE for `evidence_id` and `acknowledged_at` on `identity_erasurerecipient`. The web role must have no membership in receipt, privacy or migration roles.

```sh
python manage.py process_account_erasure reconcile --limit 100
python manage.py process_account_erasure reconcile --limit 100 --after LAST_CASE_UUID
python manage.py process_account_erasure acknowledge CASE_UUID studio-bff EVIDENCE_UUID
python manage.py process_account_erasure reconcile --request CASE_UUID
```

Run a full cursor sweep at least daily and restart at the beginning after the end cursor. The batch reports examined, completed and overdue counts. A held case can coexist with other cases advancing through the same sweep. Before the 30-day deadline, escalate missing receipts to the responsible owner and privacy operator. Inspect pending recipients, outbox age, DLQ entries and restricted evidence under their assigned database roles. Replay with the original event ID. After dependency recovery run reconciliation again. Restoring service or reaching a deadline cannot create an acknowledgement.

The privacy custodian records a hold against a specific contact or profile scope, with a separate restricted ticket and a timezone-aware review timestamp. Place the hold before erasure of that scope. The review timestamp triggers human review. Only explicit release lifts the hold. Multiple holds can cover the same scope. Place and release while authenticated as `nutmegs_privacy_hold`. This role needs SELECT on the user, request, profile and hold tables, INSERT on the hold and UPDATE on its release timestamp.

```sh
python manage.py process_account_erasure hold USER_UUID contact TICKET_UUID 2027-01-05T12:00:00Z
python manage.py process_account_erasure release USER_UUID contact TICKET_UUID
```

The worker erases unheld profile and contact data independently. It releases the original email and replaces the login address with a random non-deliverable tombstone. Recovery material, provider credentials and active grants are retired even under a contact hold. A historical Django admin entry referencing the account retains its minimal action metadata and loses its free-text representation and change message. An active hold or missing owner receipt keeps the case pending. Reserve evidence inspection for authorized staff under the operational audit policy. Redacted operational logs have a 30-day window. Minimal security audit has a 365-day floor enforced by PostgreSQL for lifecycle changes. Restrict retention DELETE privileges to the retention operator. Preserve the pseudonymous erasure ledger through backup expiry, restore/replay and any necessary legal hold. DJ-25 owns scheduling, retention jobs, alerts and restore drills.

## Rollback and recovery

Apply `identity.0006_account_lifecycle` with the migration role and drain previous application writers for the session-index backfill. A clean pre-transition migration rolls back. Once any lifecycle decision, erasure or hold exists, schema reversal refuses to remove the evidence. During application rollback close account and issuer writes and access, retain the forward database and use a version that enforces the recorded revocations. An older application that ignores session generations and terminal erasures must stay offline. Preserve event IDs and downstream receipts during retry and restore. Replay the erasure ledger before reopening traffic. Escalate a missing backup cutoff, unresolved custody transfer, compromised account or irreconcilable receipt to privacy/security and its owning domain. [Migration](../../src/domains/identity/migrations/0006_account_lifecycle.py) · [Reviewer checks](REVIEW_PACKET.md)
