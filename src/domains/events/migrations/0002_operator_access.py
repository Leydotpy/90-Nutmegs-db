from django.db import migrations

# The owning migration role owns these tables. Operators receive EXECUTE only.
FORWARD = """
CREATE FUNCTION public.nutmegs_event_operation(
    operation text, tenant uuid, record uuid, reason_code text, page_size integer
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $body$
DECLARE
    grant_name text;
    result jsonb;
    backlog jsonb;
    changed uuid;
BEGIN
    IF operation NOT IN ('inspect', 'replay') OR operation IS NULL
       OR page_size IS NULL OR page_size NOT BETWEEN 1 AND 100 THEN
        RAISE EXCEPTION 'Invalid event operation';
    END IF;
    grant_name := 'nm_event_' || operation || '_' || coalesce(replace(tenant::text, '-', ''), 'global');
    IF NOT EXISTS (
        SELECT 1 FROM pg_roles g, pg_roles actor
        WHERE g.rolname = grant_name AND actor.rolname = session_user
          AND NOT (actor.rolsuper OR actor.rolcreaterole)
          AND pg_has_role(session_user, g.oid, 'MEMBER')
    ) THEN
        INSERT INTO public.events_operatoraudit(actor,action,tenant_id,record_id,reason,created_at)
            VALUES(session_user, operation, tenant, record, 'DENIED', statement_timestamp());
        RETURN jsonb_build_object('status', 'denied');
    END IF;
    IF operation = 'inspect' THEN
        SELECT coalesce(jsonb_agg(to_jsonb(visible) ORDER BY visible.created_at DESC,visible.id), '[]'::jsonb) INTO result
        FROM (
            SELECT * FROM (
                SELECT id, mailbox, event_id, event_type, producer, audience, schema_version, sequence,
                       state, attempts, reason, created_at, available_at, lease_until, settled_at
                FROM public.events_eventrecord
                WHERE tenant_id IS NOT DISTINCT FROM tenant AND (record IS NULL OR id=record)
                UNION ALL
                SELECT id, mailbox, NULL::uuid, NULL::varchar, producer, audience, NULL::integer, NULL::bigint,
                       'quarantine', 0, reason, created_at, NULL::timestamptz, NULL::timestamptz, NULL::timestamptz
                FROM public.events_quarantinedmessage
                WHERE tenant_id IS NOT DISTINCT FROM tenant AND (record IS NULL OR id=record)
            ) metadata ORDER BY created_at DESC,id LIMIT page_size
        ) visible;
        INSERT INTO public.events_operatoraudit(actor,action,tenant_id,record_id,reason,created_at)
            VALUES(session_user, operation, tenant, record, 'INSPECTED', statement_timestamp());
        SELECT jsonb_build_object(
            'pending', count(*) FILTER (WHERE state='pending'),
            'leased', count(*) FILTER (WHERE state='leased'),
            'expired_leases', count(*) FILTER (WHERE state='leased' AND lease_until <= statement_timestamp()),
            'dead', count(*) FILTER (WHERE state='dead'),
            'oldest_unresolved_at', min(created_at)
        ) INTO backlog FROM public.events_eventrecord
        WHERE tenant_id IS NOT DISTINCT FROM tenant AND state IN ('pending','leased','dead');
        RETURN jsonb_build_object('status','ok','records',result,'backlog',backlog);
    END IF;
    IF reason_code IS NULL OR reason_code NOT IN ('dependency-restored','sequence-restored','handler-repaired') THEN
        RAISE EXCEPTION 'Invalid event replay reason';
    END IF;
    UPDATE public.events_eventrecord
       SET state='pending', attempts=0, reason='', available_at=statement_timestamp(), settled_at=NULL
       WHERE id=record AND tenant_id IS NOT DISTINCT FROM tenant AND state='dead'
         AND frame IS NOT NULL AND (mailbox='outbox' OR settled_at > statement_timestamp() - interval '7 days')
         AND reason IN ('UNAVAILABLE','OVER_CAPACITY','DEADLINE_EXCEEDED','SEQUENCE_GAP','HANDLER_FAILURE','RETRY_EXHAUSTED')
       RETURNING id INTO changed;
    INSERT INTO public.events_operatoraudit(actor,action,tenant_id,record_id,reason,created_at)
        VALUES(session_user, operation, tenant, record,
               CASE WHEN changed IS NULL THEN 'INELIGIBLE' ELSE reason_code END, statement_timestamp());
    RETURN jsonb_build_object('status', CASE WHEN changed IS NULL THEN 'ineligible' ELSE 'ok' END);
END
$body$;
REVOKE ALL ON FUNCTION public.nutmegs_event_operation(text,uuid,uuid,text,integer) FROM PUBLIC;
"""


class Migration(migrations.Migration):
    dependencies = [("events", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, "DROP FUNCTION public.nutmegs_event_operation(text,uuid,uuid,text,integer);")]
