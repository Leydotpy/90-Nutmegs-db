#!/bin/sh
# Run only with disposable PostgreSQL and Valkey services.
set -eu
cd "$(dirname "$0")/.."
export DJANGO_SETTINGS_MODULE=tests.oidc_toolkit.settings
evidence=$(mktemp -d)
trap 'rm -rf "$evidence"' EXIT

uv sync --locked --group jobs --group issuer
qualify() { uv run --locked --group jobs --group issuer "$@"; }
qualify python -m pip check
qualify python manage.py check --database default
qualify python manage.py makemigrations --check --dry-run
qualify python manage.py test tests.oidc_toolkit.checks.GrantDeadline --noinput
qualify python manage.py test tests.oidc_toolkit.checks.ProtocolChecks --noinput
uv export --locked --no-dev --group jobs --group issuer --no-emit-project --no-annotate \
    --quiet --output-file "$evidence/requirements.txt"
qualify pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
    --requirement "$evidence/requirements.txt" --cache-dir "$evidence/audit-cache"
