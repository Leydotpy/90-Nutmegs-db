from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("commerce", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION commerce_preserve() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'UPDATE' THEN
                    IF TG_TABLE_NAME IN ('commerce_plan', 'commerce_price') THEN
                        IF OLD.retired_at IS NULL AND NEW.retired_at IS NOT NULL
                            AND to_jsonb(OLD) - 'retired_at' = to_jsonb(NEW) - 'retired_at' THEN
                            RETURN NEW;
                        END IF;
                    ELSIF TG_TABLE_NAME = 'commerce_entitlementgrant' THEN
                        IF OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL
                            AND to_jsonb(OLD) - '{revoked_at,revoked_reason}'::text[]
                                = to_jsonb(NEW) - '{revoked_at,revoked_reason}'::text[] THEN
                            RETURN NEW;
                        END IF;
                    ELSIF TG_TABLE_NAME = 'commerce_subscription' THEN
                        IF OLD.status NOT IN ('expired','canceled')
                            AND (NEW.id, NEW.user_id, NEW.price_id, NEW.source_id, NEW.created_at)
                              = (OLD.id, OLD.user_id, OLD.price_id, OLD.source_id, OLD.created_at)
                            AND NEW.version = OLD.version + 1 THEN
                            RETURN NEW;
                        END IF;
                    END IF;
                END IF;
                RAISE EXCEPTION 'Preserve commercial terms and history' USING ERRCODE = '23514';
            END $$;

            CREATE TRIGGER protect_plan BEFORE UPDATE OR DELETE ON commerce_plan
                FOR EACH ROW EXECUTE FUNCTION commerce_preserve();
            CREATE TRIGGER protect_benefit BEFORE UPDATE OR DELETE ON commerce_planbenefit
                FOR EACH ROW EXECUTE FUNCTION commerce_preserve();
            CREATE TRIGGER protect_price BEFORE UPDATE OR DELETE ON commerce_price
                FOR EACH ROW EXECUTE FUNCTION commerce_preserve();
            CREATE TRIGGER protect_subscription BEFORE UPDATE OR DELETE ON commerce_subscription
                FOR EACH ROW EXECUTE FUNCTION commerce_preserve();
            CREATE TRIGGER protect_grant BEFORE UPDATE OR DELETE ON commerce_entitlementgrant
                FOR EACH ROW EXECUTE FUNCTION commerce_preserve();
            CREATE TRIGGER protect_commerce_history BEFORE UPDATE OR DELETE ON commerce_commerceaudit
                FOR EACH ROW EXECUTE FUNCTION commerce_preserve();

            CREATE FUNCTION commerce_rule_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND (
                    NEW.episode_id <> OLD.episode_id OR NEW.draft_version <= OLD.draft_version
                )) OR NOT EXISTS (
                    SELECT FROM content_episode e
                    JOIN content_show s ON s.id = e.show_id
                    LEFT JOIN creators_stewardship st ON st.show_id = s.id
                    JOIN commerce_plan p ON p.id = NEW.plan_id AND p.retired_at IS NULL
                    WHERE e.id = NEW.episode_id AND e.status = 'draft' AND e.visibility = 'plan'
                        AND e.version = NEW.draft_version
                        AND st.version IS NOT DISTINCT FROM NEW.stewardship_version
                        AND ((s.ownership = 'platform' AND p.organization_id IS NULL)
                            OR (s.ownership = 'organization' AND p.organization_id = st.organization_id))
                ) THEN
                    RAISE EXCEPTION 'Invalid episode plan revision' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER protect_episode_rule BEFORE INSERT OR UPDATE OR DELETE ON commerce_episodeplanrule
                FOR EACH ROW EXECUTE FUNCTION commerce_rule_guard();

            CREATE FUNCTION commerce_require_rule() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NEW.visibility = 'plan' AND NEW.status IN ('scheduled','published')
                    AND NOT EXISTS (
                        SELECT FROM commerce_episodeplanrule r
                        JOIN commerce_plan p ON p.id = r.plan_id AND p.retired_at IS NULL
                        LEFT JOIN creators_stewardship st ON st.show_id = NEW.show_id
                        WHERE r.episode_id = NEW.id AND r.stewardship_version IS NOT DISTINCT FROM st.version
                            AND p.organization_id IS NOT DISTINCT FROM st.organization_id
                            AND r.draft_version = OLD.version - CASE WHEN OLD.status = 'scheduled' THEN 1 ELSE 0 END
                    ) THEN
                    RAISE EXCEPTION 'Missing current episode plan' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER commerce_release BEFORE UPDATE OF status ON content_episode
                FOR EACH ROW EXECUTE FUNCTION commerce_require_rule();
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM commerce_plan) OR EXISTS (SELECT FROM commerce_entitlementgrant)
                   OR EXISTS (SELECT FROM commerce_commerceaudit) THEN
                    RAISE EXCEPTION 'Preserve populated commerce tables';
                END IF;
            END $$;
            DROP TRIGGER commerce_release ON content_episode;
            DROP TRIGGER protect_episode_rule ON commerce_episodeplanrule;
            DROP TRIGGER protect_commerce_history ON commerce_commerceaudit;
            DROP TRIGGER protect_grant ON commerce_entitlementgrant;
            DROP TRIGGER protect_subscription ON commerce_subscription;
            DROP TRIGGER protect_price ON commerce_price;
            DROP TRIGGER protect_benefit ON commerce_planbenefit;
            DROP TRIGGER protect_plan ON commerce_plan;
            DROP FUNCTION commerce_require_rule(), commerce_rule_guard(), commerce_preserve();
            """,
        )
    ]
