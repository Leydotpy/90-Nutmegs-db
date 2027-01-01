from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("creators", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION creators_protect() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Preserve creator authority and evidence' USING ERRCODE = '23514';
            END $$;
            CREATE TRIGGER creator_history BEFORE UPDATE OR DELETE ON creators_creatoraudit
                FOR EACH ROW EXECUTE FUNCTION creators_protect();
            CREATE TRIGGER creator_owner BEFORE UPDATE OF owner_id OR DELETE ON creators_organization
                FOR EACH ROW EXECUTE FUNCTION creators_protect();

            CREATE FUNCTION creators_check_member() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND (
                    (OLD.organization_id, OLD.profile_id, OLD.id)
                    IS DISTINCT FROM (NEW.organization_id, NEW.profile_id, NEW.id)
                    OR NEW.version <> OLD.version + 1
                )) OR EXISTS (
                    SELECT FROM creators_organization
                    WHERE id = NEW.organization_id AND owner_id = NEW.profile_id
                ) THEN
                    RAISE EXCEPTION 'Invalid team membership' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER creator_member_guard BEFORE INSERT OR UPDATE OR DELETE ON creators_membership
                FOR EACH ROW EXECUTE FUNCTION creators_check_member();

            CREATE FUNCTION creators_check_link() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                PERFORM FROM creators_stewardship s
                JOIN creators_network n ON n.organization_id = s.organization_id
                WHERE s.show_id = NEW.stewardship_id AND n.id = NEW.network_id
                FOR UPDATE OF s;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Network outside stewardship' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER creator_network_guard BEFORE INSERT OR UPDATE ON creators_networkshow
                FOR EACH ROW EXECUTE FUNCTION creators_check_link();
            CREATE TRIGGER creator_network_owner BEFORE UPDATE OF organization_id ON creators_network
                FOR EACH ROW EXECUTE FUNCTION creators_protect();

            CREATE FUNCTION creators_check_steward() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR NOT EXISTS (
                    SELECT FROM content_show WHERE id = NEW.show_id AND ownership = 'organization'
                ) OR (TG_OP = 'INSERT' AND NEW.version <> 1) THEN
                    RAISE EXCEPTION 'Invalid show stewardship' USING ERRCODE = '23514';
                END IF;
                IF TG_OP = 'UPDATE' AND (
                    NEW.show_id <> OLD.show_id OR NEW.version <> OLD.version + 1
                    OR EXISTS (SELECT FROM creators_networkshow WHERE stewardship_id = OLD.show_id)
                    OR NOT EXISTS (
                        SELECT FROM creators_transfer WHERE show_id = OLD.show_id
                            AND version = OLD.version AND origin_id = OLD.organization_id
                            AND destination_id = NEW.organization_id AND accepted_at IS NOT NULL
                    )
                ) THEN
                    RAISE EXCEPTION 'Missing accepted transfer' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER creator_steward_guard BEFORE INSERT OR UPDATE OR DELETE ON creators_stewardship
                FOR EACH ROW EXECUTE FUNCTION creators_check_steward();

            CREATE FUNCTION creators_close_once() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR OLD.accepted_at IS NOT NULL OR OLD.revoked_at IS NOT NULL
                   OR (to_jsonb(OLD) - 'accepted_at' - 'revoked_at')
                        IS DISTINCT FROM (to_jsonb(NEW) - 'accepted_at' - 'revoked_at') THEN
                    RAISE EXCEPTION 'Preserve invitation or transfer' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER creator_invite_once BEFORE UPDATE OR DELETE ON creators_invitation
                FOR EACH ROW EXECUTE FUNCTION creators_close_once();
            CREATE TRIGGER creator_transfer_once BEFORE UPDATE OR DELETE ON creators_transfer
                FOR EACH ROW EXECUTE FUNCTION creators_close_once();

            CREATE FUNCTION creators_check_review() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND (
                    NEW.version <> OLD.version + 1 OR
                    (OLD.id, OLD.organization_id, OLD.stewardship_version, OLD.draft_id,
                     OLD.registration_id, OLD.submitted_by_id, OLD.created_at)
                    IS DISTINCT FROM
                    (NEW.id, NEW.organization_id, NEW.stewardship_version, NEW.draft_id,
                     NEW.registration_id, NEW.submitted_by_id, NEW.created_at)
                    OR NOT ((OLD.decision = 'pending' AND NEW.decision IN ('approved','rejected','revoked'))
                         OR (OLD.decision = 'approved' AND NEW.decision = 'revoked'))
                )) THEN
                    RAISE EXCEPTION 'Invalid review change' USING ERRCODE = '23514';
                END IF;
                IF NOT EXISTS (
                    SELECT FROM content_publicationrevision d
                    JOIN creators_stewardship s ON s.show_id = d.show_id
                    WHERE d.id = NEW.draft_id AND d.status = 'draft'
                        AND s.organization_id = NEW.organization_id AND s.version = NEW.stewardship_version
                        AND ((d.kind = 'season' AND NEW.registration_id IS NULL) OR EXISTS (
                            SELECT FROM media_assetversion v JOIN media_mediaasset a ON a.id = v.asset_id
                            WHERE v.id = NEW.registration_id AND a.show_id = s.show_id
                              AND a.tenant_id = s.show_id AND a.source_id IS NULL
                              AND ((d.kind = 'show' AND a.episode_id IS NULL)
                                OR (d.kind = 'episode' AND a.episode_id = d.object_id))
                        ))
                ) THEN
                    RAISE EXCEPTION 'Invalid review scope' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER creator_review_guard BEFORE INSERT OR UPDATE OR DELETE ON creators_review
                FOR EACH ROW EXECUTE FUNCTION creators_check_review();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM creators_creatorprofile)
                   OR EXISTS (SELECT FROM creators_creatoraudit) THEN
                    RAISE EXCEPTION 'Preserve populated creator tables';
                END IF;
            END $$;
            DROP TRIGGER creator_review_guard ON creators_review;
            DROP TRIGGER creator_transfer_once ON creators_transfer;
            DROP TRIGGER creator_invite_once ON creators_invitation;
            DROP TRIGGER creator_steward_guard ON creators_stewardship;
            DROP TRIGGER creator_network_owner ON creators_network;
            DROP TRIGGER creator_network_guard ON creators_networkshow;
            DROP TRIGGER creator_member_guard ON creators_membership;
            DROP TRIGGER creator_owner ON creators_organization;
            DROP TRIGGER creator_history ON creators_creatoraudit;
            DROP FUNCTION creators_check_review(), creators_close_once(), creators_check_steward(),
                creators_check_link(), creators_check_member(), creators_protect();
            """,
        )
    ]
