from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("billing", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION billing_preserve() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'UPDATE' AND TG_TABLE_NAME = 'billing_providerbillingevent' THEN
                    IF OLD.status IN ('received', 'held') AND NEW.attempt_count = OLD.attempt_count + 1
                        AND to_jsonb(OLD) - '{status,processed_at,attempt_count,last_error}'::text[]
                          = to_jsonb(NEW) - '{status,processed_at,attempt_count,last_error}'::text[] THEN
                        RETURN NEW;
                    END IF;
                END IF;
                RAISE EXCEPTION 'Immutable billing evidence' USING ERRCODE = '23514';
            END $$;
            CREATE TRIGGER billing_intent_history BEFORE UPDATE OR DELETE ON billing_checkoutintent
                FOR EACH ROW EXECUTE FUNCTION billing_preserve();
            CREATE TRIGGER billing_delivery_history BEFORE UPDATE OR DELETE ON billing_providerbillingevent
                FOR EACH ROW EXECUTE FUNCTION billing_preserve();
            CREATE TRIGGER billing_ledger_history BEFORE UPDATE OR DELETE ON billing_ledgerentry
                FOR EACH ROW EXECUTE FUNCTION billing_preserve();
            CREATE TRIGGER billing_review_history BEFORE UPDATE OR DELETE ON billing_reconciliation
                FOR EACH ROW EXECUTE FUNCTION billing_preserve();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM billing_checkoutintent) THEN
                    RAISE EXCEPTION 'Preserve populated billing tables';
                END IF;
            END $$;
            DROP TRIGGER billing_review_history ON billing_reconciliation;
            DROP TRIGGER billing_ledger_history ON billing_ledgerentry;
            DROP TRIGGER billing_delivery_history ON billing_providerbillingevent;
            DROP TRIGGER billing_intent_history ON billing_checkoutintent;
            DROP FUNCTION billing_preserve();
            """,
        )
    ]
