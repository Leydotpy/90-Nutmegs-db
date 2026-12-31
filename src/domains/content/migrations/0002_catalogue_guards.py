from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("content", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            ALTER TABLE content_episode ADD CONSTRAINT episode_season_in_show
                FOREIGN KEY (show_id, season_id) REFERENCES content_season (show_id, id);

            CREATE FUNCTION content_guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                mutable text[] := ARRAY['status', 'version', 'scheduled_for', 'scheduled_zone',
                                        'published_at', 'updated_at'];
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    IF NEW.status <> 'draft' OR NEW.version <> 1 THEN
                        RAISE EXCEPTION 'Create a draft first' USING ERRCODE = '23514';
                    END IF;
                    RETURN NEW;
                END IF;
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'Archive catalogue records' USING ERRCODE = '23514';
                END IF;
                IF NEW.id <> OLD.id OR NEW.slug <> OLD.slug OR NEW.created_at <> OLD.created_at
                   OR (to_jsonb(NEW)->'show_id') IS DISTINCT FROM (to_jsonb(OLD)->'show_id')
                   OR (to_jsonb(NEW)->'season_id') IS DISTINCT FROM (to_jsonb(OLD)->'season_id')
                   OR (to_jsonb(NEW)->'ownership') IS DISTINCT FROM (to_jsonb(OLD)->'ownership')
                THEN
                    RAISE EXCEPTION 'Immutable catalogue identity' USING ERRCODE = '23514';
                END IF;
                IF NEW.version <> OLD.version + 1 OR NOT (
                    (OLD.status = 'draft' AND NEW.status IN ('draft','scheduled','published'))
                    OR (OLD.status = 'scheduled' AND NEW.status IN ('draft','published'))
                    OR (OLD.status = 'published' AND NEW.status = 'archived')
                    OR (OLD.status = 'archived' AND NEW.status = 'draft')
                ) THEN
                    RAISE EXCEPTION 'Invalid catalogue transition' USING ERRCODE = '23514';
                END IF;
                IF (OLD.status <> 'draft' OR NEW.status <> 'draft')
                   AND to_jsonb(NEW) - mutable IS DISTINCT FROM to_jsonb(OLD) - mutable THEN
                    RAISE EXCEPTION 'Only edit drafts' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;

            CREATE FUNCTION content_readonly() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Immutable editorial evidence' USING ERRCODE = '23514';
            END $$;
            """
            + "".join(
                f"CREATE TRIGGER guard_{name} BEFORE INSERT OR UPDATE OR DELETE ON content_{name} "
                "FOR EACH ROW EXECUTE FUNCTION content_guard_entry();"
                for name in ("show", "season", "episode")
            )
            + "".join(
                f"CREATE TRIGGER guard_{name} BEFORE UPDATE OR DELETE ON content_{name} "
                "FOR EACH ROW EXECUTE FUNCTION content_readonly();"
                for name in ("publicationrevision", "publicationaudit", "publicationintent")
            ),
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM content_show) OR EXISTS (SELECT FROM content_editorialtopic)
                   OR EXISTS (SELECT FROM content_publicationrevision) THEN
                    RAISE EXCEPTION 'Preserve populated catalogue and editorial evidence';
                END IF;
            END $$;
            """
            + "".join(
                f"DROP TRIGGER guard_{name} ON content_{name};"
                for name in (
                    "show", "season", "episode",
                    "publicationrevision", "publicationaudit", "publicationintent",
                )
            )
            + """
            DROP FUNCTION content_guard_entry();
            DROP FUNCTION content_readonly();
            ALTER TABLE content_episode DROP CONSTRAINT episode_season_in_show;
            """,
        )
    ]
