#!/bin/sh
# Run against a dedicated development/CI PostgreSQL database.
set -eu
cd "$(dirname "$0")/.."
export DJANGO_SETTINGS_MODULE=config.settings.test
evidence=$(mktemp -d)
trap 'rm -rf "$evidence"' EXIT

uv sync --locked --group jobs
UV_PROJECT_ENVIRONMENT="$PWD/event_transport/.venv" uv sync --project event_transport --locked --no-dev
uv run --locked --group jobs python -m pip check
uv run --locked --group jobs ruff format --check .
uv run --locked --group jobs ruff check .
uv run --locked --group jobs python scripts/contracts.py
# Check the same immutable comparison base validated by contracts.py in CI.
if [ -n "${CONTRACT_BASE_REV:-}" ]; then
    git -C .. diff --check "$CONTRACT_BASE_REV" HEAD
fi
uv run --locked --group jobs mypy
uv run --locked --group jobs python manage.py check --database default
uv run --locked --group jobs python manage.py makemigrations --check --dry-run
uv run --locked --group jobs python manage.py migrate --noinput
uv run --locked --group jobs python manage.py migrate --check
# Temporary observation of the test database drop. No changes to settings or database state.
cat > "$evidence/dj16_probe.py" <<'PYTHON'
import sys
import threading

import psycopg
from django.conf import settings
from django.db.backends.signals import connection_created
from django.test.runner import DiscoverRunner


class Runner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self.origins = {}
        connection_created.connect(self.origin)

    def origin(self, sender, connection, **kwargs):
        frame = sys._getframe()
        names = []
        while frame:
            if frame.f_code.co_filename.endswith(".py") and "/tests/" in frame.f_code.co_filename:
                names.append(frame.f_code.co_name)
            frame = frame.f_back
        self.origins[connection.connection.info.backend_pid] = (
            threading.current_thread().name, tuple(names[:6])
        )

    def teardown_databases(self, old_config, **kwargs):
        db = settings.DATABASES["default"]
        test_name = db["NAME"]
        stop = threading.Event()

        def observe():
            with psycopg.connect(
                dbname="postgres", host=db["HOST"], user=db["USER"], port=db["PORT"],
                password=db["PASSWORD"], autocommit=True, connect_timeout=3,
            ) as monitor:
                previous = None
                while not stop.is_set():
                    sessions = monitor.execute("""
                        SELECT pid, backend_type, state, wait_event_type, wait_event,
                               CASE WHEN query LIKE 'DROP DATABASE %%' THEN 'database teardown'
                                    ELSE 'test connection' END
                        FROM pg_stat_activity
                        WHERE pid != pg_backend_pid()
                          AND (datname = %s OR (state = 'active' AND query LIKE 'DROP DATABASE %%'))
                        ORDER BY pid
                    """, (test_name,)).fetchall()
                    if previous != sessions:
                        print("DJ16 teardown", [(s, self.origins.get(s[0])) for s in sessions], flush=True)
                        previous = sessions
                    stop.wait(0.25)

        worker = threading.Thread(target=observe, daemon=True)
        worker.start()
        try:
            return super().teardown_databases(old_config, **kwargs)
        finally:
            stop.set()
            worker.join(timeout=5)
            connection_created.disconnect(self.origin)
PYTHON
PYTHONPATH="$evidence:$PWD" uv run --locked --group jobs coverage run manage.py test --testrunner dj16_probe.Runner
uv run --locked --group jobs coverage report --show-missing
uv run --locked --group jobs python manage.py spectacular --validate --fail-on-warn --file "$evidence/openapi.yaml"
diff -u openapi.yaml "$evidence/openapi.yaml"
uv export --locked --no-dev --group jobs --no-emit-project --no-annotate --quiet \
    --output-file "$evidence/requirements.txt"
uv run --locked --group jobs pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
    --requirement "$evidence/requirements.txt" --cache-dir "$evidence/audit-cache"

# Audit the optional storage profile's registry dependencies separately. The Git SDK
# itself is pinned by commit and covered by the adapter tests, outside PyPI's index.
uv export --locked --only-group storage --no-emit-package pycflare --no-annotate --quiet \
    --output-file "$evidence/storage-requirements.txt"
uv run --locked --group jobs pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
    --requirement "$evidence/storage-requirements.txt" --cache-dir "$evidence/audit-cache"

uv export --project event_transport --locked --no-dev --no-emit-project --no-annotate --quiet \
    --output-file "$evidence/transport-requirements.txt"
uv run --locked --group jobs pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
    --requirement "$evidence/transport-requirements.txt" --cache-dir "$evidence/audit-cache"

uv run --locked --group jobs detect-secrets scan --all-files --no-verify \
    --exclude-files '__pycache__|\.pyc$|_pb2\.pyi?$' api config domains integrations nutmegs scripts tests event_transport/publish.py event_transport/pyproject.toml ../contracts \
    .env.example Dockerfile compose.yaml manage.py pyproject.toml README.md RUNTIME.md \
    ../.github/workflows/django-greenfield.yml ../.github/workflows/issuer-qualification.yml ../.github/workflows/mfa-qualification.yml > "$evidence/secrets.json"
uv run --locked --group jobs python - "$evidence/secrets.json" <<'PYTHON'
import json, sys
from pathlib import Path
findings = json.loads(Path(sys.argv[1]).read_text())["results"]
for path, records in findings.items():
    for record in records:
        print(f"{path}:{record['line_number']} {record['type']}", file=sys.stderr)
if findings:
    sys.exit(1)
print("Scoped secret scan passed")
PYTHON
