from django.db import migrations

TYPES = ("region", "country", "competition", "competitionseason", "team", "person", "fixture", "matchevent")
HISTORY = ("observation", "editorialcorrection", "projectionrepair")


class Migration(migrations.Migration):
    dependencies = [("football", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION football_check_entity() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                present boolean;
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    -- The parent and concrete child are inserted in the same transaction.
                    present := CASE NEW.kind
                        WHEN 'region' THEN EXISTS (SELECT FROM football_region WHERE entity_ptr_id = NEW.id)
                        WHEN 'country' THEN EXISTS (SELECT FROM football_country WHERE entity_ptr_id = NEW.id)
                        WHEN 'competition' THEN EXISTS (SELECT FROM football_competition WHERE entity_ptr_id = NEW.id)
                        WHEN 'competitionseason' THEN EXISTS (SELECT FROM football_competitionseason WHERE entity_ptr_id = NEW.id)
                        WHEN 'team' THEN EXISTS (SELECT FROM football_team WHERE entity_ptr_id = NEW.id)
                        WHEN 'person' THEN EXISTS (SELECT FROM football_person WHERE entity_ptr_id = NEW.id)
                        WHEN 'fixture' THEN EXISTS (SELECT FROM football_fixture WHERE entity_ptr_id = NEW.id)
                        WHEN 'matchevent' THEN EXISTS (SELECT FROM football_matchevent WHERE entity_ptr_id = NEW.id)
                        ELSE FALSE END;
                    IF NOT present THEN
                        RAISE EXCEPTION 'Football subtype missing' USING ERRCODE = '23514';
                    END IF;
                ELSIF TG_OP = 'DELETE' OR NEW.id <> OLD.id OR NEW.kind <> OLD.kind
                    OR NEW.provider <> OLD.provider OR NEW.source_id <> OLD.source_id
                    OR NEW.created_at <> OLD.created_at OR NEW.version <> OLD.version + 1
                    OR NEW.source_revision < OLD.source_revision THEN
                    RAISE EXCEPTION 'Invalid football identity or revision' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;

            CREATE CONSTRAINT TRIGGER football_typed AFTER INSERT ON football_entity
                DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION football_check_entity();
            CREATE TRIGGER football_identity BEFORE UPDATE OR DELETE ON football_entity
                FOR EACH ROW EXECUTE FUNCTION football_check_entity();

            CREATE FUNCTION football_guard_child() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' OR NOT EXISTS (
                    SELECT FROM football_entity
                    WHERE id = NEW.entity_ptr_id AND kind = TG_ARGV[0]
                ) OR (TG_OP = 'UPDATE' AND NEW.entity_ptr_id <> OLD.entity_ptr_id) THEN
                    RAISE EXCEPTION 'Invalid football subtype' USING ERRCODE = '23514';
                END IF;
                IF TG_OP = 'UPDATE' AND TG_ARGV[0] = 'team' THEN
                    IF NEW.side <> OLD.side THEN
                        RAISE EXCEPTION 'Immutable team type' USING ERRCODE = '23514';
                    END IF;
                END IF;
                RETURN NEW;
            END $$;

            CREATE FUNCTION football_guard_event() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'UPDATE' AND NEW.fixture_id <> OLD.fixture_id THEN
                    RAISE EXCEPTION 'Cannot move an event' USING ERRCODE = '23514';
                END IF;
                PERFORM FROM football_fixture WHERE entity_ptr_id = NEW.fixture_id
                    AND (NEW.team_id IS NULL OR NEW.team_id IN (home_id, away_id)) FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Event team outside fixture' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER football_event BEFORE INSERT OR UPDATE ON football_matchevent
                FOR EACH ROW EXECUTE FUNCTION football_guard_event();

            CREATE FUNCTION football_guard_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF EXISTS (
                    SELECT FROM football_matchevent WHERE fixture_id = NEW.entity_ptr_id
                    AND team_id IS NOT NULL AND team_id IS DISTINCT FROM NEW.home_id
                    AND team_id IS DISTINCT FROM NEW.away_id
                ) THEN
                    RAISE EXCEPTION 'Fixture has events for another team' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER football_participants BEFORE UPDATE OF home_id, away_id ON football_fixture
                FOR EACH ROW EXECUTE FUNCTION football_guard_fixture();

            CREATE FUNCTION football_guard_stint() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'Preserve squad history' USING ERRCODE = '23514';
                END IF;
                IF TG_OP = 'UPDATE' AND (
                    NEW.id <> OLD.id OR
                    (NEW.person_id, NEW.team_id, NEW.role, NEW.starts_at)
                    IS DISTINCT FROM (OLD.person_id, OLD.team_id, OLD.role, OLD.starts_at)
                    OR OLD.ends_at IS NOT NULL
                ) THEN
                    RAISE EXCEPTION 'Preserve squad history' USING ERRCODE = '23514';
                END IF;
                PERFORM FROM football_person WHERE entity_ptr_id = NEW.person_id FOR UPDATE;
                IF EXISTS (
                    SELECT FROM football_squadmembership s
                    JOIN football_team t ON t.entity_ptr_id = s.team_id
                    WHERE s.person_id = NEW.person_id AND s.role = NEW.role AND s.id <> NEW.id
                    AND t.side = (SELECT side FROM football_team WHERE entity_ptr_id = NEW.team_id)
                    AND tstzrange(s.starts_at, s.ends_at, '[)')
                        && tstzrange(NEW.starts_at, NEW.ends_at, '[)')
                ) THEN
                    RAISE EXCEPTION 'Overlapping squad membership' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER football_stints_guard BEFORE INSERT OR UPDATE OR DELETE ON football_squadmembership
                FOR EACH ROW EXECUTE FUNCTION football_guard_stint();

            CREATE FUNCTION football_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Retain football evidence' USING ERRCODE = '23514';
            END $$;
            """
            + "".join(
                f"CREATE TRIGGER football_type_{name} BEFORE INSERT OR UPDATE OR DELETE ON "
                f"football_{name} FOR EACH ROW EXECUTE FUNCTION football_guard_child('{name}');"
                for name in TYPES
            )
            + "".join(
                f"CREATE TRIGGER football_history_{name} BEFORE UPDATE OR DELETE ON "
                f"football_{name} FOR EACH ROW EXECUTE FUNCTION football_immutable();"
                for name in HISTORY
            ),
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM football_entity) THEN
                    RAISE EXCEPTION 'Preserve populated football tables';
                END IF;
            END $$;
            DROP TRIGGER football_typed ON football_entity;
            DROP TRIGGER football_identity ON football_entity;
            DROP TRIGGER football_event ON football_matchevent;
            DROP TRIGGER football_participants ON football_fixture;
            DROP TRIGGER football_stints_guard ON football_squadmembership;
            """
            + "".join(
                f"DROP TRIGGER football_type_{name} ON football_{name};" for name in TYPES
            )
            + "".join(
                f"DROP TRIGGER football_history_{name} ON football_{name};" for name in HISTORY
            )
            + """
            DROP FUNCTION football_check_entity(), football_guard_child(),
                football_guard_event(), football_guard_fixture(), football_guard_stint(),
                football_immutable();
            """,
        )
    ]
