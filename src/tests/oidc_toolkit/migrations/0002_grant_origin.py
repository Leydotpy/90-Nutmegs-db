from django.db import migrations

INSTALL = """
CREATE FUNCTION oidc_toolkit_keep_origin() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.user_id, NEW.client_id, NEW.issuer, NEW.authenticated_at, NEW.expires_at)
        IS DISTINCT FROM
       (OLD.user_id, OLD.client_id, OLD.issuer, OLD.authenticated_at, OLD.expires_at)
       OR (OLD.family IS NOT NULL AND NEW.family IS DISTINCT FROM OLD.family)
       OR (NEW.code_id IS NOT NULL AND NEW.code_id IS DISTINCT FROM OLD.code_id)
    THEN RAISE EXCEPTION 'Grant origin is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER oidc_toolkit_keep_origin BEFORE UPDATE ON oidc_toolkit_grantwindow
FOR EACH ROW EXECUTE FUNCTION oidc_toolkit_keep_origin();
"""
REMOVE = """
DROP TRIGGER oidc_toolkit_keep_origin ON oidc_toolkit_grantwindow;
DROP FUNCTION oidc_toolkit_keep_origin();
"""


class Migration(migrations.Migration):
    dependencies = [("oidc_toolkit", "0001_initial")]
    operations = [migrations.RunSQL(INSTALL, REMOVE)]
