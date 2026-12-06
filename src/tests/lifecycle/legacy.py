"""Synthetic, offline Clerk reconciliation for DJ-06H. No importer or runtime identity backend."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
from uuid import UUID


@dataclass(frozen=True)
class Source:
    legacy_pk: str
    subject: str
    verified_email: str | None
    social: tuple[tuple[str, str], ...] = ()
    consent_refs: tuple[str, ...] = ()


@dataclass(frozen=True)
class Proof:
    """Independently adjudicated recovery that binds both identities to this exact source row."""

    issuer: str
    subject: str
    legacy_pk: str
    user_id: UUID


@dataclass(frozen=True)
class Reference:
    key: str
    owner_pk: str
    kind: str


@dataclass(frozen=True)
class Plan:
    links: tuple[Proof, ...]
    quarantine: tuple[tuple[str, str], ...]
    references: tuple[tuple[str, str], ...]

    def fingerprint(self):
        # This local checksum is a reconciliation artifact. No raw PII in the report.
        rows = [(p.issuer, p.subject, p.legacy_pk, str(p.user_id)) for p in self.links]
        encoded = json.dumps([rows, self.quarantine, self.references], separators=(",", ":"))
        return sha256(encoded.encode()).hexdigest()


def rehearse(*, issuer, rows, proofs, target_emails, references, validated_refs, existing=()):
    """Typed fixture records exclude credentials. Email can veto a link, never establish one."""
    if not issuer or not issuer.startswith("https://"):
        raise ValueError("A pinned fixture issuer is required")
    from django.core.exceptions import ValidationError

    from domains.identity.emails import canonical_email

    normalized, invalid = [], set()
    for row in rows:
        try:
            mail = canonical_email(row.verified_email) if row.verified_email else None
        except ValidationError:
            mail = None
            invalid.add(row.legacy_pk)
        normalized.append(replace(row, verified_email=mail))
    rows = normalized
    targets_by_email = defaultdict(set)
    for uid, mail in target_emails.items():
        targets_by_email[canonical_email(mail)].add(uid)
    subject_claims = defaultdict(set)
    subject_counts = Counter(r.subject for r in rows)
    pk_counts = Counter(r.legacy_pk for r in rows)
    email_counts = Counter(r.verified_email for r in rows if r.verified_email)
    social_counts = Counter(binding for r in rows for binding in set(r.social))
    candidates = defaultdict(set)
    target_claims = defaultdict(set)
    pk_claims = defaultdict(set)
    for proof in (*existing, *proofs):
        key = (proof.issuer, proof.subject, proof.legacy_pk)
        candidates[key].add(proof.user_id)
        subject_claims[proof.issuer, proof.subject].add((proof.legacy_pk, proof.user_id))
        target_claims[proof.user_id].add(key)
        pk_claims[proof.issuer, proof.legacy_pk].add(proof.subject)
    links, exceptions, matched = [], [], {}
    for row in rows:
        key = (issuer, row.subject, row.legacy_pk)
        ids = candidates[key]
        uid = next(iter(ids)) if len(ids) == 1 else None
        if not row.subject or not row.legacy_pk:
            reason = "missing_source_key"
        elif subject_counts[row.subject] != 1 or pk_counts[row.legacy_pk] != 1:
            reason = "ambiguous_source"
        elif row.legacy_pk in invalid:
            reason = "invalid_verified_contact"
        elif row.verified_email and email_counts[row.verified_email] > 1:
            reason = "shared_verified_contact"
        elif any(social_counts[s] > 1 for s in row.social):
            reason = "conflicting_social_subject"
        elif uid is None or uid not in target_emails:
            reason = "independent_recovery_required"
        elif (
            len(subject_claims[issuer, row.subject]) != 1
            or len(target_claims[uid]) != 1
            or len(pk_claims[issuer, row.legacy_pk]) != 1
        ):
            reason = "crosswalk_conflict"
        elif row.verified_email and targets_by_email[row.verified_email] - {uid}:
            reason = "local_contact_collision"
        else:
            links.append(Proof(*key, uid))
            matched[row.legacy_pk] = row
            continue
        exceptions.append((row.legacy_pk, reason))
    results = []
    ref_counts = Counter((r.kind, r.key) for r in references)
    for ref in references:
        if ref.owner_pk not in pk_counts:
            result = "orphan"
        elif ref.owner_pk not in matched:
            result = "quarantined_owner"
        elif ref_counts[ref.kind, ref.key] != 1 or ref.kind not in {
            "membership",
            "entitlement",
            "ownership",
            "staff",
            "consent",
            "history",
        }:
            result = "ambiguous_reference"
        elif ref.kind == "consent" and ref.key not in matched[ref.owner_pk].consent_refs:
            result = "missing_consent_receipt"
        elif ref.kind == "staff":
            result = "new_appointment_and_mfa_required"
        elif (ref.key, ref.owner_pk, ref.kind) not in validated_refs:
            result = "owner_validation_required"
        else:
            result = "eligible_for_domain_review"
        results.append((ref.key, result))
    return Plan(
        tuple(sorted(links, key=lambda p: (p.issuer, p.subject))),
        tuple(sorted(exceptions)),
        tuple(sorted(results)),
    )
