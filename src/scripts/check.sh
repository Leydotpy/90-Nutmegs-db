#!/bin/sh
# Run against a dedicated development/CI PostgreSQL database.
set -eu
cd "$(dirname "$0")/.."
export DJANGO_SETTINGS_MODULE=config.settings.test
evidence=$(mktemp -d)
trap 'rm -rf "$evidence"' EXIT

uv sync --locked
uv run --locked python -m pip check
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked python manage.py check --database default
uv run --locked python manage.py makemigrations --check --dry-run
uv run --locked python manage.py migrate --noinput
uv run --locked python manage.py migrate --check
uv run --locked coverage run manage.py test
uv run --locked coverage report --show-missing
uv run --locked python manage.py spectacular --validate --fail-on-warn --file "$evidence/openapi.yaml"
diff -u openapi.yaml "$evidence/openapi.yaml"
uv export --locked --no-dev --extra identity --no-emit-project --no-annotate --quiet \
    --output-file "$evidence/requirements.txt"
uv run --locked pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
    --requirement "$evidence/requirements.txt" --cache-dir "$evidence/audit-cache"
