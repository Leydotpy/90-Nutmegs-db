from django.db import migrations, models


class Migration(migrations.Migration):
    # Extend the platform-only constraint only when the authority tables exist.
    dependencies = [
        ("content", "0003_season_namespace"),
        ("creators", "0002_guards"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="show", name="show_steward"),
        migrations.AddConstraint(
            model_name="show",
            constraint=models.CheckConstraint(
                condition=models.Q(ownership__in=["platform", "organization"])
                | models.Q(ownership="unassigned", status="draft"),
                name="show_steward",
            ),
        ),
        migrations.RunSQL(
            """
            CREATE FUNCTION content_require_approval() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                parent uuid;
                category text := substr(TG_TABLE_NAME, 9);
                draft_version bigint := OLD.version;
            BEGIN
                IF NEW.status NOT IN ('scheduled','published') THEN
                    RETURN NEW;
                END IF;
                IF category = 'show' THEN
                    parent := NEW.id;
                ELSE
                    parent := NEW.show_id;
                END IF;
                IF EXISTS (SELECT FROM content_show WHERE id = parent AND ownership = 'platform') THEN
                    RETURN NEW;
                END IF;
                IF OLD.status = 'scheduled' THEN
                    draft_version := draft_version - 1;
                END IF;
                IF NOT EXISTS (
                    SELECT FROM creators_stewardship s
                    JOIN creators_review r ON r.organization_id = s.organization_id
                        AND r.stewardship_version = s.version
                    JOIN content_publicationrevision d ON d.id = r.draft_id
                    WHERE s.show_id = parent AND d.show_id = parent AND d.object_id = NEW.id
                        AND d.kind = category AND d.version = draft_version AND d.status = 'draft'
                        AND r.decision = 'approved' AND r.rights_ticket IS NOT NULL
                        AND (category = 'season' OR EXISTS (
                            SELECT FROM media_assetversion v WHERE v.id = r.registration_id
                                AND v.state = 'ready'
                        ))
                ) THEN
                    RAISE EXCEPTION 'Missing organization approval' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER content_review_show BEFORE UPDATE ON content_show
                FOR EACH ROW EXECUTE FUNCTION content_require_approval();
            CREATE TRIGGER content_review_season BEFORE UPDATE ON content_season
                FOR EACH ROW EXECUTE FUNCTION content_require_approval();
            CREATE TRIGGER content_review_episode BEFORE UPDATE ON content_episode
                FOR EACH ROW EXECUTE FUNCTION content_require_approval();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM creators_creatorprofile) THEN
                    RAISE EXCEPTION 'Preserve populated creator tables';
                END IF;
            END $$;
            DROP TRIGGER content_review_episode ON content_episode;
            DROP TRIGGER content_review_season ON content_season;
            DROP TRIGGER content_review_show ON content_show;
            DROP FUNCTION content_require_approval();
            """,
        ),
    ]
