from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("media", "0002_guards")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION media_guard_removal() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    IF NEW.confirmed_at IS NOT NULL OR NOT EXISTS (
                        SELECT FROM media_assetversion v
                        JOIN media_uploadintent i ON i.version_id = v.id
                        WHERE v.id = NEW.version_id AND v.state IN ('withdrawn','expired','quarantined')
                          AND NEW.not_before >= GREATEST(i.expires_at, v.changed_at) + INTERVAL '24 hours'
                    ) THEN
                        RAISE EXCEPTION 'Invalid removal window' USING ERRCODE = '23514';
                    END IF;
                ELSIF TG_OP = 'DELETE'
                    OR (OLD.id, OLD.version_id, OLD.not_before)
                        IS DISTINCT FROM (NEW.id, NEW.version_id, NEW.not_before)
                    OR OLD.confirmed_at IS NOT NULL OR NEW.confirmed_at IS NULL
                    OR NEW.confirmed_at < NEW.not_before
                    OR NOT EXISTS (
                        SELECT FROM media_assetversion
                        WHERE id = NEW.version_id AND state = 'deleting' AND NOT hold
                    ) THEN
                    RAISE EXCEPTION 'Preserve removal evidence' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER media_retention BEFORE INSERT OR UPDATE OR DELETE ON media_removal
                FOR EACH ROW EXECUTE FUNCTION media_guard_removal();

            CREATE FUNCTION media_guard_variant() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS (
                    SELECT FROM media_uploadintent i
                    WHERE i.version_id = NEW.registration_id AND i.role = NEW.role
                ) THEN
                    RAISE EXCEPTION 'Unexpected variant role' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER media_variant_role BEFORE INSERT ON media_mediavariant
                FOR EACH ROW EXECUTE FUNCTION media_guard_variant();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM media_mediaasset) THEN
                    RAISE EXCEPTION 'Preserve populated media tables';
                END IF;
            END $$;
            DROP TRIGGER media_variant_role ON media_mediavariant;
            DROP TRIGGER media_retention ON media_removal;
            DROP FUNCTION media_guard_variant(), media_guard_removal();
            """,
        )
    ]
