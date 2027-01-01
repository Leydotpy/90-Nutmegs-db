from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("playback", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION playback_scope() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_TABLE_NAME = 'playback_listeningsession' THEN
                    IF NOT EXISTS (SELECT FROM playback_playbackdevice d
                                   WHERE d.id = NEW.device_id AND d.history_id = NEW.history_id
                                   AND (NEW.state IN ('stopped', 'ended') OR d.revoked_at IS NULL))
                       OR NOT EXISTS (SELECT FROM playback_playbackprogress p
                                     WHERE p.id = NEW.progress_id AND p.history_id = NEW.history_id) THEN
                        RAISE EXCEPTION 'Playback scope mismatch' USING ERRCODE = '23514';
                    END IF;
                    IF TG_OP = 'UPDATE' AND (
                        OLD.state NOT IN ('playing','paused') OR NEW.version <> OLD.version + 1
                        OR (NEW.device_id, NEW.progress_id, NEW.history_id, NEW.key, NEW.request_hash)
                          <> (OLD.device_id, OLD.progress_id, OLD.history_id, OLD.key, OLD.request_hash)
                    ) THEN
                        RAISE EXCEPTION 'Stale playback lease' USING ERRCODE = '23514';
                    END IF;
                ELSIF TG_TABLE_NAME = 'playback_playbackdevice' THEN
                    IF OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL
                        OR (OLD.history_id, OLD.installation) <> (NEW.history_id, NEW.installation) THEN
                        RAISE EXCEPTION 'Immutable device binding' USING ERRCODE = '23514';
                    END IF;
                ELSIF TG_TABLE_NAME = 'playback_playbackprogress' THEN
                    IF (OLD.history_id, OLD.episode_id, OLD.programme)
                        IS DISTINCT FROM (NEW.history_id, NEW.episode_id, NEW.programme)
                        OR NEW.version <> OLD.version + 1 THEN
                        RAISE EXCEPTION 'Invalid checkpoint' USING ERRCODE = '23514';
                    END IF;
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER playback_lease BEFORE INSERT OR UPDATE ON playback_listeningsession
                FOR EACH ROW EXECUTE FUNCTION playback_scope();
            CREATE TRIGGER playback_binding BEFORE UPDATE ON playback_playbackdevice
                FOR EACH ROW EXECUTE FUNCTION playback_scope();
            CREATE TRIGGER playback_owner BEFORE UPDATE ON playback_playbackprogress
                FOR EACH ROW EXECUTE FUNCTION playback_scope();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM playback_listenerhistory) THEN
                    RAISE EXCEPTION 'Preserve populated playback tables';
                END IF;
            END $$;
            DROP TRIGGER playback_owner ON playback_playbackprogress;
            DROP TRIGGER playback_binding ON playback_playbackdevice;
            DROP TRIGGER playback_lease ON playback_listeningsession;
            DROP FUNCTION playback_scope();
            """,
        )
    ]
