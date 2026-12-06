# Platform staff access v1

DJ-06G qualifies the confidential `90nutmegs-admin` client against the installed issuer on an isolated HTTPS origin. Register the exact resource `{issuer}/api/v1/staff/` and request the minimum scopes for the operation. The Admin BFF keeps credentials server-side, enforces its own same-origin CSRF boundary and clears its local session on revocation. Public application settings expose the account flows only. [BFF integration](../../bff/v1/README.md) · [Issuer configuration](../../../src/tests/staff_access/settings.py)

## Who may act

An actor needs an active account with a verified primary email and a current appointment. Each appointment fixes a role, a specific enrolled authenticator and a start time. The issuer checks the appointment, its corresponding Django group and the live group permission. Adding an extra group, a direct permission or a staff flag cannot expand the appointment. Superuser accounts are ineligible. [Authority and role definitions](../../../src/domains/identity/staff.py)

| Appointed role | Additional authority |
|---|---|
| `security` | Propose and independently approve standing appointments. Revoke another appointment immediately. |
| `audit` | Read the paginated staff audit and its read-only Django console. |
| `billing` | Pass the platform check for a billing command. |
| `export` | Pass the platform check for a data export. |
| `moderation` | Pass the platform check for a moderation override. |
| `operations` | Pass the platform check for a destructive command. |
| `recovery` | Propose or independently approve one temporary incident responder. |
| `responder` | Read the audit and revoke another appointment for up to 15 minutes. |

The signed ID token records primary sign-in in `auth_time`. Step-up requires a subsequent explicit allauth reauthentication using the reviewed TOTP or a user-verified passkey. Prefer a passkey for staff. The issuer binds the server-recorded proof time and factor to the canonical user, appointment, issuer, Admin client, device and grant family. A recovery-code session cannot enter Admin. Public social sign-in, client headers, claimed roles, `amr` and `acr` supply no staff authority. [Issuer binding](../../../src/tests/staff_access/issuer.py) · [Assurance tests](../../../src/tests/staff_access/checks.py)

Use an opaque access token on the server backchannel. Authorization Code with S256, the confidential client and the pinned resource are required. The Admin BFF has a 15-minute idle and four-hour absolute limit. Every staff grant ends by five minutes after the reviewed proof and by the end of any temporary appointment. Rotation cannot extend either deadline. On expiry, repeat central step-up and obtain a new grant. Code exchange, renewal, protected access and approval recheck live state. [BFF session policy](../../bff/v1/README.md) · [Grant enforcement](../../../src/tests/bff/issuer.py)

## Staff resource

All operations use the exact `/api/v1/staff/` resource. POST accepts a JSON object. A retry key is a UUID supplied in the `Idempotency-Key` header. Subject, request and change-ticket IDs are UUIDs. The factor is the integer identifier of the target's enrolled authenticator. It contains no credential material.

| Request | Authorization and result |
|---|---|
| `GET` | `staff.read`. Returns the actor's verified `sub`. |
| `GET ?view=audit` | `staff.read` and audit permission. Returns up to 25 rows newest first in `items`. Pass `next_before` as `before` for the next page. A null cursor ends the listing. |
| `GET ?request=<uuid>` | `staff.read`, `staff.manage` and the matching custodian role. Returns the reviewed subject, factor, role, ticket, requester and decision times. The subject and unrelated roles receive 404. |
| `POST {"operation":"propose","subject":"…","role":"audit","factor":123,"ticket":"…"}` | `staff.manage`, security custodian and retry key. Returns 201 with `request`, `expires_at` and a `Location` for independent review. |
| `POST {"operation":"emergency","subject":"…","factor":123,"ticket":"…"}` | Same receipt. Requires a recovery custodian, a retry key and an unappointed target. The server fixes the responder role. |
| `POST {"operation":"approve","request":"…"}` | `staff.manage` and a different custodian of the same class. Returns 204. The subject cannot approve. Repeating the same completed approval as its approver returns 204. |
| `POST {"operation":"deprovision","subject":"…","ticket":"…"}` | `staff.manage`, revoke permission and a retry key. Returns 204 on commit. Existing staff grants lose protected access on the next request. Replaying that removal leaves a later appointment intact. |

Proposals fix the target, role, reviewed factor, ticket and target revision. Both custodians must retain the required authority and live proof through approval. A changed target or elapsed proposal requires fresh review. Replaying the same proposal with the same actor, operation and key returns the original receipt. A conflicting intent returns 409. Retry an uncertain removal with its original key while the decision receipt is retained. Revocation receipts have a 365-day minimum retention. Clients should display the receipt before approval. [Resource adapter](../../../src/tests/staff_access/views.py) · [Transaction boundaries](../../../src/domains/identity/staff.py)

Responses specify `Cache-Control: no-store, private`. Failure responses carry `error.code`, `error.message`, an empty `error.details` object and a `request_id`. Malformed fields return 400, unaccepted credentials 401, insufficient authority 403 and stale decisions or conflicting retry keys 409. A 429 includes `Retry-After` for the 30 POSTs per user per minute throttle. Database and rate-limit cache unavailability fail closed with 503. [Response handling](../../../src/tests/staff_access/views.py)

## Installation, recovery and audit

1. For the first installation in the staff profile, independently verify two different active nonsuperuser identities, their enrolled factors and the authorized offline change ticket. From a restricted operator shell run `python manage.py bootstrap_staff --custodian USER_ONE FACTOR_ONE --custodian USER_TWO FACTOR_TWO --ticket TICKET_UUID`. The command installs exactly two security custodians in one transaction. Both need fresh step-up. PostgreSQL permanently records that the ceremony occurred.
2. Use the normal two-custodian flow to appoint at least two independent recovery custodians in advance of an incident. Keep the offline identity and factor reviews with the change ticket. Replacing a reviewed factor or role creates a fresh tenure and retires its existing proofs.
3. During an incident, one recovery custodian proposes a verified, unappointed responder against the incident ticket. A second reviews the receipt and approves. The responder uses their own enrolled factor to inspect the audit and revoke compromised appointments. Access expires automatically at the deadline. Run `python manage.py expire_staff_incidents` in that profile to clear expired flags and record expiry. Retrying is safe. Revoke the responder earlier when containment is complete.
4. If two independent recovery custodians are unavailable, contain the incident by closing the staff ingress and follow the separately authorized offline identity-recovery process. The installation latch prevents a second bootstrap. Recover ordinary custodians through reviewed appointment changes when independent authority is available.

The ledger records actors, targets, role, action, ticket, request and correlation IDs and time. It omits email, tokens, session keys and factor material. PostgreSQL prevents changes to recorded events and protects them from deletion for 365 days. Operations owns restricted evidence storage, retention review and scheduling cleanup before activation. The Django console lists only staff audit evidence, accepts safe methods and checks the central session's own live, read-scoped Admin grant and audit permission on each request. [Management commands](../../../src/domains/identity/management/commands) · [Database protections](../../../src/domains/identity/migrations/0005_staff_access.py) · [Console](../../../src/domains/identity/admin.py)

## Domain handoff

Owning services for billing, exports, moderation overrides and destructive actions must call `platform_actor(verified_token, capability, authorize_target=…)` inside their command transaction. Pass a toolkit-verified credential. The helper requires `staff.action`, fresh reviewed proof and the matching live role. The server-side callback must check the selected object, tenant, current membership and any independent approvals the command requires under its own lock. The return value is the verified actor UUID. This concern implements staff appointment decisions. Each business domain owns its mutations, approval records and tests. [Platform entry check](../../../src/tests/staff_access/issuer.py)

DJ-11 owns Studio teams and creator permissions. Use a Studio client/resource grant, the current creator membership, object policy and issuer-verified recent step-up for sensitive publishing or financial commands. An Admin grant cannot establish a Studio membership. Live frontend integration and physical provider exercises belong to DJ-24. [Identity contract](../../IDENTITY_CLIENT_CONTRACT.md)
