from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("transcripts", "0001_initial")]
    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION text_span_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'INSERT' AND EXISTS (
                    SELECT FROM transcripts_revision
                    WHERE id = NEW.revision_id AND status = 'draft'
                      AND track <> 'summary' AND duration_ms >= NEW.end_ms
                ) THEN
                    RETURN NEW;
                ELSIF TG_OP = 'DELETE' AND EXISTS (
                    SELECT FROM transcripts_revision
                    WHERE id = OLD.revision_id AND status = 'erased'
                ) THEN
                    RETURN OLD;
                END IF;
                RAISE EXCEPTION 'Immutable or invalid timed text' USING ERRCODE = '23514';
            END $$;
            CREATE TRIGGER text_segment_guard BEFORE INSERT OR UPDATE OR DELETE
                ON transcripts_segment FOR EACH ROW EXECUTE FUNCTION text_span_guard();
            CREATE TRIGGER text_chapter_guard BEFORE INSERT OR UPDATE OR DELETE
                ON transcripts_chapter FOR EACH ROW EXECUTE FUNCTION text_span_guard();

            CREATE FUNCTION text_revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                mutable text[] := ARRAY['status', 'reviewer', 'reviewed_at', 'erased_at', 'summary'];
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    IF NEW.status <> 'draft' OR NEW.reviewer IS NOT NULL OR NOT EXISTS (
                        SELECT FROM media_assetversion v
                        JOIN media_mediaasset a ON a.id = v.asset_id
                        JOIN media_mediavariant m ON m.registration_id = v.id
                        JOIN transcripts_edition e ON e.episode_id = a.episode_id
                        WHERE e.id = NEW.edition_id AND v.id = NEW.source_id
                          AND v.state = 'ready' AND m.role = 'master'
                          AND m.duration_ms = NEW.duration_ms
                    ) THEN
                        RAISE EXCEPTION 'Invalid text source' USING ERRCODE = '23514';
                    END IF;
                    IF NEW.canonical_id IS NOT NULL AND NOT EXISTS (
                        SELECT FROM transcripts_revision r WHERE r.id = NEW.canonical_id
                          AND r.edition_id = NEW.edition_id AND r.source_id = NEW.source_id
                          AND r.episode_version = NEW.episode_version
                          AND r.status = 'published' AND r.track = 'transcript'
                    ) THEN
                        RAISE EXCEPTION 'Invalid canonical transcript' USING ERRCODE = '23514';
                    END IF;
                ELSIF TG_OP = 'DELETE' OR OLD.status = 'erased'
                   OR (to_jsonb(NEW) - mutable) IS DISTINCT FROM (to_jsonb(OLD) - mutable)
                   OR (NEW.status <> 'erased' AND NEW.summary <> OLD.summary)
                   OR (OLD.status <> 'draft' AND
                      (NEW.reviewer, NEW.reviewed_at) IS DISTINCT FROM (OLD.reviewer, OLD.reviewed_at))
                   OR NOT (
                       (OLD.status = 'draft' AND NEW.status = 'published')
                       OR (OLD.status IN ('draft', 'published') AND NEW.status IN ('retired','stale'))
                       OR NEW.status = 'erased'
                   ) THEN
                    RAISE EXCEPTION 'Immutable revision' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER text_revision BEFORE INSERT OR UPDATE OR DELETE
                ON transcripts_revision FOR EACH ROW EXECUTE FUNCTION text_revision_guard();

            -- A generic processing plan cannot commit a specialist job on its own.
            CREATE FUNCTION text_job_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS (
                    SELECT FROM transcripts_textrequest r
                    JOIN transcripts_edition e ON e.id = r.edition_id
                    JOIN processing_workflow f ON f.id = NEW.workflow_id
                    JOIN media_assetversion v ON v.id = f.source_id
                    JOIN media_mediaasset a ON a.id = v.asset_id
                    WHERE r.job_id = NEW.id AND r.source_id = f.source_id
                      AND r.episode_version = f.target_version AND e.episode_id = a.episode_id
                      AND r.track = CASE NEW.operation
                          WHEN 30 THEN 'transcript' WHEN 40 THEN 'summary' WHEN 41 THEN 'translation'
                      END
                ) THEN
                    RAISE EXCEPTION 'Missing text admission' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE CONSTRAINT TRIGGER text_job_context AFTER INSERT ON processing_processingjob
                DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.operation IN (30, 40, 41))
                EXECUTE FUNCTION text_job_guard();

            CREATE FUNCTION text_request_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR OLD.invalidated_at IS NOT NULL OR NEW.invalidated_at IS NULL
                   OR (to_jsonb(NEW) - 'invalidated_at') IS DISTINCT FROM
                      (to_jsonb(OLD) - 'invalidated_at') THEN
                    RAISE EXCEPTION 'Immutable text request' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER text_request BEFORE UPDATE OR DELETE ON transcripts_textrequest
                FOR EACH ROW EXECUTE FUNCTION text_request_guard();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM transcripts_edition) THEN
                    RAISE EXCEPTION 'Preserve populated transcript tables';
                END IF;
            END $$;
            DROP TRIGGER text_job_context ON processing_processingjob;
            DROP FUNCTION text_job_guard();
            DROP TRIGGER text_request ON transcripts_textrequest;
            DROP TRIGGER text_revision ON transcripts_revision;
            DROP TRIGGER text_chapter_guard ON transcripts_chapter;
            DROP TRIGGER text_segment_guard ON transcripts_segment;
            DROP FUNCTION text_request_guard(), text_revision_guard(), text_span_guard();
            """,
        )
    ]
