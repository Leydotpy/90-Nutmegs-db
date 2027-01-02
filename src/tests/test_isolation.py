import ast
import sys
from importlib import import_module
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase


class IsolationTests(TestCase):
    def test_target_module_origins_and_graph(self):
        root = Path(settings.BASE_DIR)
        identity = apps.get_app_config("identity")
        self.assertEqual(Path(identity.path).resolve(), root / "domains" / "identity")
        for name in ("config", "api", "api.v1", "domains", "domains.identity.migrations"):
            self.assertTrue(Path(import_module(name).__file__).resolve().is_relative_to(root))
        loader = MigrationLoader(connection)
        self.assertEqual(
            {app for app, _ in loader.disk_migrations},
            {
                "socialaccount",
                "account",
                "identity",
                "events",
                "auth",
                "admin",
                "sessions",
                "content",
                "contenttypes",
                "football",
                "media",
                "processing",
                "creators",
                "commerce",
                "billing",
                "playback",
                "library",
                "transcripts",
            },
        )
        catalogue = apps.get_app_config("content")
        self.assertEqual(Path(catalogue.path).resolve(), root / "domains" / "content")
        original = loader.graph.forwards_plan(("content", "0003_season_namespace"))
        self.assertEqual({app for app, _ in original}, {"content"})
        for migration in loader.graph.leaf_nodes("content"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertIn(("creators", "0002_guards"), ancestors)
            self.assertFalse({"processing", "events", "football"} & {app for app, _ in ancestors})
        football = apps.get_app_config("football")
        self.assertEqual(Path(football.path).resolve(), root / "domains" / "football")
        for migration in loader.graph.leaf_nodes("football"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertEqual({app for app, _ in ancestors}, {"football", "content"})
        media = apps.get_app_config("media")
        self.assertEqual(Path(media.path).resolve(), root / "domains" / "media")
        for migration in loader.graph.leaf_nodes("media"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertEqual({app for app, _ in ancestors}, {"media", "content"})
        processing = apps.get_app_config("processing")
        self.assertEqual(Path(processing.path).resolve(), root / "domains" / "processing")
        for migration in loader.graph.leaf_nodes("processing"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertEqual({app for app, _ in ancestors}, {"processing", "media", "content"})
        creators = apps.get_app_config("creators")
        self.assertEqual(Path(creators.path).resolve(), root / "domains" / "creators")
        for migration in loader.graph.leaf_nodes("creators"):
            parents = {app for app, _ in loader.graph.forwards_plan(migration)}
            self.assertTrue({"identity", "content", "media", "creators"} <= parents)
            self.assertFalse({"processing", "events", "football"} & parents)
        commerce = apps.get_app_config("commerce")
        self.assertEqual(Path(commerce.path).resolve(), root / "domains" / "commerce")
        for migration in loader.graph.leaf_nodes("commerce"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertIn(("content", "0004_organization_publication"), ancestors)
            self.assertIn(("creators", "0002_guards"), ancestors)
            self.assertIn(("identity", "0001_initial"), ancestors)
            self.assertFalse({"events", "processing", "football"} & {app for app, _ in ancestors})
        billing = apps.get_app_config("billing")
        self.assertEqual(Path(billing.path).resolve(), root / "domains" / "billing")
        for migration in loader.graph.leaf_nodes("billing"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertIn(("commerce", "0002_guards"), ancestors)
            self.assertIn(("identity", "0001_initial"), ancestors)
            self.assertFalse({"events", "processing", "football"} & {app for app, _ in ancestors})
        playback = apps.get_app_config("playback")
        self.assertEqual(Path(playback.path).resolve(), root / "domains" / "playback")
        for migration in loader.graph.leaf_nodes("playback"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertIn(("content", "0004_organization_publication"), ancestors)
            self.assertIn(("identity", "0001_initial"), ancestors)
            self.assertFalse(
                {"billing", "events", "processing", "football"} & {app for app, _ in ancestors}
            )
        library = apps.get_app_config("library")
        self.assertEqual(Path(library.path).resolve(), root / "domains" / "library")
        for migration in loader.graph.leaf_nodes("library"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertIn(("content", "0004_organization_publication"), ancestors)
            self.assertIn(("identity", "0001_initial"), ancestors)
            self.assertIn(("football", "0001_initial"), ancestors)
            self.assertFalse(
                {"billing", "events", "processing", "playback", "commerce"}
                & {app for app, _ in ancestors}
            )
        transcripts = apps.get_app_config("transcripts")
        self.assertEqual(Path(transcripts.path).resolve(), root / "domains" / "transcripts")
        for migration in loader.graph.leaf_nodes("transcripts"):
            ancestors = loader.graph.forwards_plan(migration)
            self.assertEqual(
                {app for app, _ in ancestors},
                {
                    "transcripts",
                    "processing",
                    "media",
                    "content",
                    "creators",
                    "identity",
                    "auth",
                    "contenttypes",
                },
            )
        plan = loader.graph.forwards_plan(("admin", "0001_initial"))
        self.assertLess(
            plan.index(("identity", "0001_initial")), plan.index(("admin", "0001_initial"))
        )
        legacy = root.parent / "app"
        self.assertNotIn(str(legacy), sys.path)
        self.assertFalse(
            any(
                Path(origin).resolve().is_relative_to(legacy)
                for module in tuple(sys.modules.values())
                if (origin := getattr(module, "__file__", None))
            )
        )

    def test_source_has_no_legacy_imports(self):
        root = Path(settings.BASE_DIR)
        files = [root / "manage.py"]
        for package in ("api", "config", "domains", "integrations", "nutmegs"):
            files.extend((root / package).rglob("*.py"))
        for source in files:
            tree = ast.parse(source.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module or ""]
                else:
                    continue
                for name in names:
                    self.assertNotIn(name.split(".")[0], {"app", "apps", "conf"}, (source, name))
