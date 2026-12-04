# ADR 0009 · One-way storage for recovery codes

**Proposed on 4 December 2026. Owner: identity. Decision requested from the human reviewer.**

DJ-06E requires recovery codes to be displayed once, stored as one-way verifiers, and consumed once. The approved account stack delegates MFA to django-allauth. On PostgreSQL, its 65.23.1 release retains a regenerating seed after the account holder has viewed the codes. The native adapter can encrypt that seed. Anyone able to read the data and use the application's decryption key can still recover unused codes. The display-once setting and consumed-code mask solve different problems from one-way storage. [Concern](../../agents/DJ-06E_mfa_passkeys_and_session_lifecycle.md) · [Provider implementation](https://github.com/pennersr/django-allauth/blob/65.23.1/allauth/mfa/recovery_codes/internal/auth.py) · [Configuration](https://github.com/pennersr/django-allauth/blob/65.23.1/docs/mfa/configuration.rst)

The MFA package files in the official 65.23.0 and 65.23.1 source distributions matched. The released authenticator selects its recovery implementation directly. The published adapter provides encryption and decryption hooks, with no supported choice of one-way recovery verifier. The PostgreSQL qualification gate checks the presence of the seed field after first display. Its failure reveals no account data or credentials. [Authenticator](https://github.com/pennersr/django-allauth/blob/65.23.1/allauth/mfa/models.py) · [Adapter](https://github.com/pennersr/django-allauth/blob/65.23.1/allauth/mfa/adapter.py) · [Qualification gate](../../src/tests/mfa_sessions/checks.py)

## Proposed decision

Authorize DJ-06E to qualify a narrowly scoped change to django-allauth's recovery-code provider. Prefer a maintained upstream release if one becomes available. Otherwise, permit evaluation of a separately versioned patch to that provider, pinned by immutable revision and package hash, with a recorded maintenance owner and upgrade procedure. Django's maintained password-hashing APIs would generate and verify independently salted one-way verifiers. Allauth would continue to own enrollment, authentication and consumption. The change would use the existing browser, factor and issuer interfaces. Any use outside the qualification profile would need separate review. [Django password management](https://docs.djangoproject.com/en/5.2/topics/auth/passwords/)

The reviewer may instead elect to wait for a maintained release that implements one-way storage. Under either decision, DJ-06E can finish only after the same PostgreSQL storage gate passes. The proposed decision authorizes work on the blocker. Acceptance and rollout remain separate decisions.

## Conditions for acceptance

- Deliver fresh codes once, after verified reauthentication. Preserve only salted verifiers and consumption state after issuance. Keep codes, verifiers, seeds and factor material out of logs and traces.
- Exercise generation, first display, later reads, rotation, concurrent redemption and rate-limited failure through the public account interfaces. A concurrent use of the same code must have one winner. Rotating the set must retire all old codes atomically.
- Validate storage after first display and generation of a replacement set, then rerun the TOTP, passkey, session, issuer and ordinary application checks. Record the provider provenance, supported upgrade path, maintenance cost and rollback evidence.
- The normal application has never issued codes under this qualification. If a future installation contains reversible sets, require new codes after independent proof and retire the old sets. On a failed rollout, close enrollment and affected grants and require fresh proof. An older binary must never reactivate a retired set.

The decision keeps DJ-06E blocked until a qualifying implementation passes. [Review evidence](../dj-06e/REVIEW_PACKET.md)
