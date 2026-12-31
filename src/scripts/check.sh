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
# DJ-09 schema preview in a disposable process before installing the new app.
uv run --locked --group jobs python - <<'PYTHON'
import django
from django.conf import settings
from django.core.management import call_command
settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, "domains.media"]
django.setup()
call_command("check", databases=["default"])
call_command("makemigrations", "media", dry_run=True, verbosity=3)
print("End DJ-09 schema preview")
PYTHON
# Resolve the proposed storage group against a disposable copy of the approved lock.
cp pyproject.toml uv.lock "$evidence/"
python - "$evidence/pyproject.toml" <<'PYTHON'
import sys
from pathlib import Path
path = Path(sys.argv[1])
path.write_text(path.read_text().replace("dev = [\n", '''storage = ["pycflare[storages,media] @ git+https://github.com/Leydotpy/pycflare.git@f214c80de3843d47f0593386a60169c77e8bc801"]
dev = [
    {include-group = "storage"},
'''))
PYTHON
uv lock --directory "$evidence"
python - "$evidence/uv.lock" <<'PYTHON'
import difflib, sys
from pathlib import Path
print("DJ-09 lock preview")
print("".join(difflib.unified_diff(Path("uv.lock").read_text().splitlines(True),
      Path(sys.argv[1]).read_text().splitlines(True), "uv.lock", "uv.lock")), end="")
print("End DJ-09 lock preview")
PYTHON
uv run --locked --group jobs ruff format --diff .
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
uv run --locked --group jobs coverage run manage.py test
uv run --locked --group jobs coverage report --show-missing
uv run --locked --group jobs python manage.py spectacular --validate --fail-on-warn --file "$evidence/openapi.yaml"
diff -u openapi.yaml "$evidence/openapi.yaml"
uv export --locked --no-dev --group jobs --no-emit-project --no-annotate --quiet \
    --output-file "$evidence/requirements.txt"
uv run --locked --group jobs pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
    --requirement "$evidence/requirements.txt" --cache-dir "$evidence/audit-cache"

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
