"""Allow the disposable database drop the existing DDL budget, only after tests."""

from unittest.mock import patch

from django.db import connection
from django.test.runner import DiscoverRunner

from config.environment import database


class PostgreSQLRunner(DiscoverRunner):
    def teardown_databases(self, old_config, **kwargs):
        # Django opens an administrative connection for DROP DATABASE. Keep the normal
        # statement limit for every test, and restore it even if teardown itself fails.
        options = connection.settings_dict["OPTIONS"]
        ddl = database(secure=False, migration=True)["default"]["OPTIONS"]
        with patch.dict(options, options=ddl["options"]):
            return super().teardown_databases(old_config, **kwargs)
