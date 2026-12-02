from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

GUARDS = """
ALTER TABLE account_emailaddress ADD CONSTRAINT identity_address_canonical
CHECK (email COLLATE "C" = normalize(lower(btrim(email) COLLATE pg_c_utf8), NFC) COLLATE "C"
       AND email ~ '^[^@[:space:]]+@[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?([.][a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$');
CREATE UNIQUE INDEX identity_reserved_address ON account_emailaddress (email COLLATE "C");

CREATE FUNCTION identity_lock_addresses(first_email text, second_email text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE address text;
BEGIN
    FOR address IN SELECT DISTINCT item COLLATE "C" FROM unnest(ARRAY[first_email, second_email]) item
                   WHERE item IS NOT NULL ORDER BY 1 LOOP
        PERFORM pg_advisory_xact_lock(hashtextextended('email:' || address, 0));
    END LOOP;
END $$;

CREATE FUNCTION identity_guard_address_owner() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE owner_id uuid;
BEGIN
    PERFORM identity_lock_addresses(CASE WHEN TG_OP = 'UPDATE' THEN OLD.email END, NEW.email);
    IF TG_TABLE_NAME = 'identity_user' THEN
        owner_id := NEW.id;
    ELSE
        owner_id := NEW.user_id;
    END IF;
    IF EXISTS (SELECT FROM account_emailaddress WHERE email = NEW.email AND user_id <> owner_id)
       OR EXISTS (SELECT FROM identity_user WHERE email = NEW.email AND id <> owner_id) THEN
        RAISE EXCEPTION 'Address already reserved' USING ERRCODE = '23505';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER identity_claim_login BEFORE INSERT OR UPDATE OF email ON identity_user
FOR EACH ROW EXECUTE FUNCTION identity_guard_address_owner();
CREATE TRIGGER identity_claim_address BEFORE INSERT OR UPDATE OF email, user_id ON account_emailaddress
FOR EACH ROW EXECUTE FUNCTION identity_guard_address_owner();

CREATE FUNCTION identity_check_primary() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE affected uuid[];
BEGIN
    IF TG_TABLE_NAME = 'identity_user' THEN
        affected := ARRAY[NEW.id];
    ELSE
        affected := ARRAY[CASE WHEN TG_OP <> 'INSERT' THEN OLD.user_id END,
                          CASE WHEN TG_OP <> 'DELETE' THEN NEW.user_id END];
    END IF;
    IF EXISTS (SELECT FROM identity_user u WHERE u.id = ANY(affected)
               AND EXISTS (SELECT FROM account_emailaddress a WHERE a.user_id = u.id AND a.verified)
               AND NOT EXISTS (SELECT FROM account_emailaddress a WHERE a.user_id = u.id
                               AND a.verified AND a."primary" AND a.email = u.email)) THEN
        RAISE EXCEPTION 'Verified primary must match login' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER identity_login_primary AFTER INSERT OR UPDATE OF email ON identity_user
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION identity_check_primary();
CREATE CONSTRAINT TRIGGER identity_address_primary AFTER INSERT OR UPDATE OR DELETE ON account_emailaddress
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION identity_check_primary();

DO $$ BEGIN
    IF EXISTS (SELECT FROM account_emailaddress a JOIN identity_user u ON a.email = u.email WHERE a.user_id <> u.id)
       OR EXISTS (SELECT FROM identity_user u WHERE EXISTS
                  (SELECT FROM account_emailaddress a WHERE a.user_id = u.id AND a.verified)
                  AND NOT EXISTS (SELECT FROM account_emailaddress a WHERE a.user_id = u.id
                                  AND a.verified AND a."primary" AND a.email = u.email)) THEN
        RAISE EXCEPTION 'Existing address ownership conflict requires review';
    END IF;
END $$;
"""

REVERSE = """
DROP TRIGGER identity_address_primary ON account_emailaddress;
DROP TRIGGER identity_login_primary ON identity_user;
DROP FUNCTION identity_check_primary();
DROP TRIGGER identity_claim_address ON account_emailaddress;
DROP TRIGGER identity_claim_login ON identity_user;
DROP FUNCTION identity_guard_address_owner();
DROP FUNCTION identity_lock_addresses(text, text);
DROP INDEX identity_reserved_address;
ALTER TABLE account_emailaddress DROP CONSTRAINT identity_address_canonical;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0002_account_foundation"),
        ("account", "0009_emailaddress_unique_primary_email"),
    ]

    operations = [
        migrations.CreateModel(
            name="PendingSignup",
            fields=[
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,
                    primary_key=True, serialize=False, to=settings.AUTH_USER_MODEL)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
        ),
        migrations.RunSQL(GUARDS, REVERSE),
    ]
