from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0003_public_accounts"),
        ("socialaccount", "0006_alter_socialaccount_extra_data"),
    ]

    operations = [
        migrations.RunSQL(
            """
            ALTER TABLE socialaccount_socialaccount ADD CONSTRAINT identity_social_minimum
                CHECK (provider IN ('google', 'apple') AND uid <> '' AND extra_data = '{}'::jsonb);
            ALTER TABLE socialaccount_socialtoken ADD CONSTRAINT identity_no_provider_tokens CHECK (false);
            ALTER TABLE socialaccount_socialapp ADD CONSTRAINT identity_external_registrations CHECK (false);
            CREATE FUNCTION identity_keep_social_owner() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF (NEW.provider, NEW.uid, NEW.user_id) IS DISTINCT FROM (OLD.provider, OLD.uid, OLD.user_id) THEN
                    RAISE EXCEPTION 'Provider binding is immutable' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER identity_social_owner BEFORE UPDATE OF provider, uid, user_id
            ON socialaccount_socialaccount FOR EACH ROW EXECUTE FUNCTION identity_keep_social_owner();
            """,
            """
            DROP TRIGGER identity_social_owner ON socialaccount_socialaccount;
            DROP FUNCTION identity_keep_social_owner();
            ALTER TABLE socialaccount_socialapp DROP CONSTRAINT identity_external_registrations;
            ALTER TABLE socialaccount_socialtoken DROP CONSTRAINT identity_no_provider_tokens;
            ALTER TABLE socialaccount_socialaccount DROP CONSTRAINT identity_social_minimum;
            """,
        )
    ]
