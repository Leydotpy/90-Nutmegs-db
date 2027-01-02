from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase
from django.test.runner import DiscoverRunner

from tests.runner import PostgreSQLRunner


class TeardownTests(SimpleTestCase):
    def test_ddl_timeout_is_limited_to_teardown_and_does_not_hide_failures(self):
        options = connection.settings_dict["OPTIONS"]
        original = options.copy()
        self.assertIn("statement_timeout=5000 ", original["options"])

        def fail(old_config):
            self.assertIn("statement_timeout=120000 ", options["options"])
            self.assertIn("lock_timeout=2000 ", options["options"])
            raise RuntimeError("teardown failed")

        with patch.object(DiscoverRunner, "teardown_databases", side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, "teardown failed"):
                PostgreSQLRunner().teardown_databases([])
        self.assertEqual(options, original)
