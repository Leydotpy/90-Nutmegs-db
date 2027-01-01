from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("library", "0001_initial")]
    operations = [
        migrations.RunSQL(
            """
            ALTER TABLE library_playlist ADD CONSTRAINT library_private_folder
                FOREIGN KEY (owner_id, folder_id) REFERENCES library_folder (owner_id, id)
                DEFERRABLE INITIALLY DEFERRED;

            CREATE FUNCTION library_owner_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF (OLD.user_id, OLD.guest, OLD.expires_at) IS DISTINCT FROM
                   (NEW.user_id, NEW.guest, NEW.expires_at)
                   OR OLD.merged_into_id IS NOT NULL
                   OR NEW.version <> OLD.version + 1
                   OR (NEW.merged_into_id IS NOT NULL AND NOT EXISTS (
                       SELECT FROM library_queue WHERE id = NEW.merged_into_id
                       AND user_id IS NOT NULL
                   )) THEN
                    RAISE EXCEPTION 'Invalid library owner or revision' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER library_identity BEFORE UPDATE ON library_queue
                FOR EACH ROW EXECUTE FUNCTION library_owner_guard();

            CREATE FUNCTION library_manual_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_TABLE_NAME = 'library_playlist' THEN
                    IF OLD.kind <> NEW.kind THEN
                        RAISE EXCEPTION 'Immutable playlist kind' USING ERRCODE = '23514';
                    END IF;
                ELSIF NOT EXISTS (
                    SELECT FROM library_playlist WHERE id = NEW.playlist_id AND kind = 'manual'
                ) THEN
                    RAISE EXCEPTION 'Manual playlist required' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER library_kind BEFORE UPDATE ON library_playlist
                FOR EACH ROW EXECUTE FUNCTION library_manual_guard();
            CREATE TRIGGER library_membership BEFORE INSERT OR UPDATE ON library_playlistitem
                FOR EACH ROW EXECUTE FUNCTION library_manual_guard();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM library_queue) THEN
                    RAISE EXCEPTION 'Preserve populated library tables';
                END IF;
            END $$;
            DROP TRIGGER library_membership ON library_playlistitem;
            DROP TRIGGER library_kind ON library_playlist;
            DROP FUNCTION library_manual_guard();
            DROP TRIGGER library_identity ON library_queue;
            DROP FUNCTION library_owner_guard();
            ALTER TABLE library_playlist DROP CONSTRAINT library_private_folder;
            """,
        )
    ]
