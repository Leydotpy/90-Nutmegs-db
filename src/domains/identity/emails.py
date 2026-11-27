from django.core.exceptions import ValidationError
from django.db import DEFAULT_DB_ALIAS, connections
from email_validator import EmailNotValidError, validate_email


def canonical_email(value: str | None, using: str = DEFAULT_DB_ALIAS) -> str:
    if not value:
        raise ValidationError("An email address is required.", code="required")
    try:
        address = validate_email(value.strip(), check_deliverability=False)
    except EmailNotValidError as exc:
        raise ValidationError("Enter a valid email address.", code="invalid") from exc

    key = f"{address.local_part}@{address.ascii_domain}"
    if key.isascii():
        return key.lower()
    # PostgreSQL 17's Unicode tables define the storage key for every writer.
    with connections[using].cursor() as cursor:
        cursor.execute("SELECT normalize(lower(btrim(%s) COLLATE pg_c_utf8), NFC)", [key])
        return cursor.fetchone()[0]
