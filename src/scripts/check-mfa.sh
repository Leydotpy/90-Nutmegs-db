#!/bin/sh
# Run against disposable PostgreSQL and Valkey. Factor keys exist only in the test process.
set -eu
cd "$(dirname "$0")/.."
export DJANGO_SETTINGS_MODULE=tests.mfa_sessions.settings
check() { uv run --locked --group jobs --group issuer --group webauthn-test "$@"; }
controls() {
    check python -m pip check
    check python manage.py check --database default
    check python manage.py makemigrations --check --dry-run
    check python manage.py test tests.mfa_sessions.checks.FactorChecks \
        tests.mfa_sessions.checks.SessionChecks tests.mfa_sessions.browser_checks --noinput
    evidence=$(mktemp -d)
    trap 'rm -rf "$evidence"' EXIT
    uv export --locked --no-dev --group jobs --group issuer --group webauthn-test \
        --no-emit-project --no-annotate --quiet --output-file "$evidence/requirements.txt"
    check pip-audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
        --requirement "$evidence/requirements.txt" --cache-dir "$evidence/audit-cache"
}
storage() {
    check python manage.py test tests.mfa_sessions.checks.RecoveryStorageGate --noinput
}
case "${1:-all}" in
    controls) controls ;;
    storage) storage ;;
    all) controls; storage ;;
    *) echo "Usage: check-mfa.sh [all|controls|storage]" >&2; exit 2 ;;
esac
