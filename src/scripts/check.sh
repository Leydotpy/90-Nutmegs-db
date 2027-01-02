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
checks_failed=0
uv run --locked --group jobs ruff format --diff . || checks_failed=1
uv run --locked --group jobs ruff check . || checks_failed=1
uv run --locked --group jobs python scripts/contracts.py
# Check the same immutable comparison base validated by contracts.py in CI.
if [ -n "${CONTRACT_BASE_REV:-}" ]; then
    git -C .. diff --check "$CONTRACT_BASE_REV" HEAD
fi
uv run --locked --group jobs mypy || checks_failed=1
uv run --locked --group jobs python manage.py check --database default
uv run --locked --group jobs python manage.py makemigrations --check --dry-run
uv run --locked --group jobs python manage.py migrate --noinput
uv run --locked --group jobs python manage.py migrate --check
git -C .. diff --check 249f5d34bfe3fce5385955c15c5d364c1fca4998 HEAD
uv run --locked --group jobs python manage.py spectacular --urlconf api.v1.transcripts --validate --fail-on-warn --file "$evidence/text.yaml"
diff -u ../contracts/transcripts/v1/openapi.yaml "$evidence/text.yaml" || checks_failed=1
uv run --locked --group jobs python manage.py test tests.test_transcripts tests.test_transcripts_api tests.test_processing tests.test_isolation --noinput --durations 4
[ "$checks_failed" = 0 ] || exit 1
uv run --locked --group jobs coverage run manage.py test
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
