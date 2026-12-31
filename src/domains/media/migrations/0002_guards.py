from django.db import migrations

FROZEN = ("mediaasset", "uploadintent", "registration", "mediavariant", "mediaaudit")


class Migration(migrations.Migration):
    dependencies = [("media", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION media_check_asset() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NEW.episode_id IS NOT NULL AND NOT EXISTS (
                    SELECT FROM content_episode WHERE id = NEW.episode_id AND show_id = NEW.show_id
                ) THEN
                    RAISE EXCEPTION 'Foreign episode' USING ERRCODE = '23514';
                END IF;
                IF NEW.source_id IS NOT NULL THEN
                    PERFORM FROM media_assetversion v JOIN media_mediaasset a ON v.asset_id = a.id
                    WHERE v.id = NEW.source_id AND v.state = 'ready'
                      AND a.tenant_id = NEW.tenant_id AND a.show_id = NEW.show_id
                      AND a.episode_id IS NOT DISTINCT FROM NEW.episode_id
                      AND (a.access = NEW.access OR NEW.access = 'private')
                    FOR UPDATE OF v;
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'Invalid media parent' USING ERRCODE = '23514';
                    END IF;
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER media_ownership BEFORE INSERT ON media_mediaasset
                FOR EACH ROW EXECUTE FUNCTION media_check_asset();

            CREATE FUNCTION media_check_version() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    IF NEW.state <> 'pending' THEN
                        RAISE EXCEPTION 'Invalid initial state' USING ERRCODE = '23514';
                    END IF;
                    RETURN NEW;
                END IF;
                IF TG_OP = 'DELETE' OR (OLD.id, OLD.asset_id, OLD.revision, OLD.created_at)
                    IS DISTINCT FROM (NEW.id, NEW.asset_id, NEW.revision, NEW.created_at) THEN
                    RAISE EXCEPTION 'Immutable media revision' USING ERRCODE = '23514';
                END IF;
                IF NEW.state = OLD.state THEN
                    IF NEW.hold <> OLD.hold AND OLD.state IN ('deleting', 'deleted') THEN
                        RAISE EXCEPTION 'Deletion already started' USING ERRCODE = '23514';
                    END IF;
                    RETURN NEW;
                END IF;
                IF NOT (
                    (OLD.state = 'pending' AND NEW.state = 'issuing') OR
                    (OLD.state = 'issuing' AND NEW.state = 'unknown') OR
                    (OLD.state IN ('issuing', 'unknown') AND NEW.state = 'issued') OR
                    (OLD.state IN ('pending', 'issuing', 'issued', 'unknown')
                      AND NEW.state IN ('expired', 'quarantined')) OR
                    (OLD.state = 'issued' AND NEW.state = 'ready') OR
                    (OLD.state IN ('ready', 'pending', 'issued', 'unknown') AND NEW.state = 'withdrawn') OR
                    (OLD.state IN ('withdrawn', 'expired', 'quarantined') AND NEW.state = 'deleting') OR
                    (OLD.state = 'deleting' AND NEW.state = 'deleted')
                ) THEN
                    RAISE EXCEPTION 'Invalid media transition' USING ERRCODE = '23514';
                END IF;
                IF NEW.state = 'ready' AND NOT EXISTS (
                    SELECT FROM media_mediavariant WHERE registration_id = NEW.id
                ) THEN
                    RAISE EXCEPTION 'Missing verified media' USING ERRCODE = '23514';
                END IF;
                IF NEW.state IN ('deleting', 'deleted') AND (
                    OLD.hold OR NEW.hold OR NOT EXISTS (
                        SELECT FROM media_removal WHERE version_id = NEW.id AND not_before <= statement_timestamp()
                        AND (NEW.state <> 'deleted' OR confirmed_at IS NOT NULL)
                    )
                ) THEN
                    RAISE EXCEPTION 'Removal not authorized' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER media_lifecycle BEFORE INSERT OR UPDATE OR DELETE ON media_assetversion
                FOR EACH ROW EXECUTE FUNCTION media_check_version();

            CREATE FUNCTION media_check_location() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR OLD.resource IS NOT NULL
                    OR (OLD.id, OLD.version_id, OLD.product, OLD.namespace)
                    IS DISTINCT FROM (NEW.id, NEW.version_id, NEW.product, NEW.namespace)
                    OR NOT EXISTS (SELECT FROM media_assetversion WHERE id = NEW.version_id
                                   AND state IN ('issuing', 'unknown')) THEN
                    RAISE EXCEPTION 'Immutable storage reference' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER media_location BEFORE UPDATE OR DELETE ON media_storagelocation
                FOR EACH ROW EXECUTE FUNCTION media_check_location();

            CREATE FUNCTION media_check_registration() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                PERFORM FROM media_assetversion v
                JOIN media_uploadintent i ON i.version_id = v.id
                JOIN media_storagelocation l ON l.version_id = v.id
                WHERE v.id = NEW.version_id AND v.state = 'issued' AND l.resource IS NOT NULL
                  AND NEW.sha256 = i.expected_sha256 AND NEW.size = i.expected_bytes
                  AND NEW.detected_type = i.content_type AND NEW.verified_at < i.expires_at
                FOR UPDATE OF v;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Unmatched media evidence' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER media_evidence BEFORE INSERT ON media_registration
                FOR EACH ROW EXECUTE FUNCTION media_check_registration();

            CREATE FUNCTION media_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Preserve media evidence' USING ERRCODE = '23514';
            END $$;
            """ + "".join(
                f"CREATE TRIGGER media_keep_{table} BEFORE UPDATE OR DELETE ON media_{table} "
                "FOR EACH ROW EXECUTE FUNCTION media_frozen();" for table in FROZEN
            ),
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM media_mediaasset) THEN
                    RAISE EXCEPTION 'Preserve populated media tables';
                END IF;
            END $$;
            DROP TRIGGER media_ownership ON media_mediaasset;
            DROP TRIGGER media_lifecycle ON media_assetversion;
            DROP TRIGGER media_location ON media_storagelocation;
            DROP TRIGGER media_evidence ON media_registration;
            """ + "".join(
                f"DROP TRIGGER media_keep_{table} ON media_{table};" for table in FROZEN
            ) + """
            DROP FUNCTION media_check_asset(), media_check_version(), media_check_location(),
                media_check_registration(), media_frozen();
            """,
        )
    ]
