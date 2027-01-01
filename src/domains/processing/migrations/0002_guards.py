from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("processing", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION processing_guard_edge() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP <> 'INSERT' OR NOT EXISTS (
                    SELECT FROM processing_processingjob child
                    JOIN processing_processingjob parent ON parent.workflow_id = child.workflow_id
                    WHERE child.id = NEW.from_processingjob_id AND parent.id = NEW.to_processingjob_id
                      AND parent.position < child.position AND child.sequence = 0
                ) THEN
                    RAISE EXCEPTION 'Dependency must precede job' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER processing_dag BEFORE INSERT OR UPDATE OR DELETE
                ON processing_processingjob_requires
                FOR EACH ROW EXECUTE FUNCTION processing_guard_edge();

            CREATE FUNCTION processing_guard_job() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR OLD.state IN ('SUCCEEDED', 'FAILED', 'CANCELLED', 'EXPIRED')
                    OR (OLD.id, OLD.workflow_id, OLD.operation, OLD.profile, OLD.position, OLD.optional)
                       IS DISTINCT FROM
                       (NEW.id, NEW.workflow_id, NEW.operation, NEW.profile, NEW.position, NEW.optional)
                    OR NEW.sequence NOT BETWEEN OLD.sequence AND OLD.sequence + 1
                    OR (NEW.state = 'SUCCEEDED' AND NOT EXISTS (
                        SELECT FROM processing_processingattempt
                        WHERE job_id = NEW.id AND state = 'SUCCEEDED'
                    )) THEN
                    RAISE EXCEPTION 'Preserve processing job' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER processing_step BEFORE UPDATE OR DELETE ON processing_processingjob
                FOR EACH ROW EXECUTE FUNCTION processing_guard_job();

            CREATE FUNCTION processing_guard_attempt() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND (
                    OLD.finished_at IS NOT NULL OR
                    (OLD.id, OLD.job_id, OLD.number, OLD.submitted_id, OLD.submitted_at, OLD.expires_at)
                    IS DISTINCT FROM
                    (NEW.id, NEW.job_id, NEW.number, NEW.submitted_id, NEW.submitted_at, NEW.expires_at)
                    OR OLD.destination_id IS NOT NULL AND OLD.destination_id IS DISTINCT FROM NEW.destination_id
                    OR OLD.cancel_id IS NOT NULL AND OLD.cancel_id IS DISTINCT FROM NEW.cancel_id
                )) THEN
                    RAISE EXCEPTION 'Preserve processing evidence' USING ERRCODE = '23514';
                END IF;
                IF NEW.destination_id IS NOT NULL AND NOT EXISTS (
                    SELECT FROM processing_processingjob j
                    JOIN processing_workflow f ON j.workflow_id = f.id
                    JOIN media_assetversion v ON v.id = NEW.destination_id
                    JOIN media_mediaasset a ON a.id = v.asset_id
                    WHERE j.id = NEW.job_id AND a.source_id = f.source_id
                      AND a.tenant_id = f.tenant_id AND a.access = 'private'
                      AND (NEW.state <> 'SUCCEEDED' OR (
                          v.state = 'ready' AND f.withdrawn_at IS NULL AND
                          NEW.finished_at < NEW.expires_at AND NEW.completed_at < NEW.expires_at
                          AND EXISTS (SELECT FROM media_assetversion s
                                      WHERE s.id = f.source_id AND s.state = 'ready')
                      ))
                ) THEN
                    RAISE EXCEPTION 'Invalid output lineage' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER processing_attempt_evidence BEFORE INSERT OR UPDATE OR DELETE
                ON processing_processingattempt FOR EACH ROW EXECUTE FUNCTION processing_guard_attempt();

            CREATE FUNCTION processing_guard_workflow() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND (
                    (OLD.id, OLD.tenant_id, OLD.source_id, OLD.target_version, OLD.actor_id,
                     OLD.retry_key, OLD.fingerprint, OLD.created_at, OLD.deadline)
                    IS DISTINCT FROM
                    (NEW.id, NEW.tenant_id, NEW.source_id, NEW.target_version, NEW.actor_id,
                     NEW.retry_key, NEW.fingerprint, NEW.created_at, NEW.deadline)
                    OR OLD.withdrawn_at IS NOT NULL AND OLD.withdrawn_at IS DISTINCT FROM NEW.withdrawn_at
                    OR OLD.cancelled_at IS NOT NULL AND (OLD.cancelled_at, OLD.cancelled_by)
                        IS DISTINCT FROM (NEW.cancelled_at, NEW.cancelled_by)
                )) THEN
                    RAISE EXCEPTION 'Preserve processing intent' USING ERRCODE = '23514';
                END IF;
                IF TG_OP = 'INSERT' AND NOT EXISTS (
                    SELECT FROM media_assetversion v JOIN media_mediaasset a ON a.id = v.asset_id
                    WHERE v.id = NEW.source_id AND v.state = 'ready' AND a.tenant_id = NEW.tenant_id
                      AND a.source_id IS NULL
                ) THEN
                    RAISE EXCEPTION 'Invalid input lineage' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER processing_intent BEFORE INSERT OR UPDATE OR DELETE
                ON processing_workflow FOR EACH ROW EXECUTE FUNCTION processing_guard_workflow();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM processing_workflow) THEN
                    RAISE EXCEPTION 'Preserve populated processing tables';
                END IF;
            END $$;
            DROP TRIGGER processing_intent ON processing_workflow;
            DROP TRIGGER processing_attempt_evidence ON processing_processingattempt;
            DROP TRIGGER processing_step ON processing_processingjob;
            DROP FUNCTION processing_guard_job();
            DROP TRIGGER processing_dag ON processing_processingjob_requires;
            DROP FUNCTION processing_guard_workflow(), processing_guard_attempt(), processing_guard_edge();
            """,
        )
    ]
