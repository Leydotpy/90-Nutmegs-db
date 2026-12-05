#!/bin/sh
# The approved provider patch is installed only into this disposable environment.
set -eu
cd "$(dirname "$0")/.."
case "${1:-all}" in
    all|controls|storage|bff) ;;
    *) echo "Usage: check-mfa.sh [all|controls|storage|bff]" >&2; exit 2 ;;
esac
export DJANGO_SETTINGS_MODULE=tests.mfa_sessions.settings
evidence=$(mktemp -d)
trap 'rm -rf "$evidence"' EXIT
export UV_PROJECT_ENVIRONMENT="$evidence/venv"
uv sync --locked --group jobs --group issuer --group webauthn-test
python="$UV_PROJECT_ENVIRONMENT/bin/python"
"$python" tests/mfa_sessions/provider/build.py "$evidence"
uv pip install --python "$python" --no-deps --reinstall "$evidence"/*.whl
controls() {
    "$python" -m pip check
    "$python" -m mypy tests/mfa_sessions/provider/build.py tests/mfa_sessions/provider/recovery.py
    "$python" manage.py check --database default
    "$python" manage.py makemigrations --check --dry-run
    "$python" manage.py test tests.mfa_sessions.checks.FactorChecks \
        tests.mfa_sessions.checks.SessionChecks tests.mfa_sessions.browser_checks --noinput
    uv export --locked --no-dev --group jobs --group issuer --group webauthn-test \
        --no-emit-project --no-annotate --quiet --output-file "$evidence/requirements.txt"
    "$python" -m pip_audit --vulnerability-service pypi --require-hashes --disable-pip --strict \
        --requirement "$evidence/requirements.txt" --cache-dir "$evidence/audit-cache"
}
storage() {
    "$python" manage.py test tests.mfa_sessions.checks.RecoveryStorageGate \
        tests.mfa_sessions.recovery_checks --noinput
}
case "${1:-all}" in
    bff)
        export DJANGO_SETTINGS_MODULE=tests.bff.settings
        "$python" -m pip check
        "$python" -m mypy --config-file tests/bff/mypy.ini tests/bff/application.py \
            tests/bff/client.py tests/bff/guest.py tests/bff/issuer.py tests/bff/routes.py tests/bff/server.py
        "$python" manage.py check --database default
        "$python" manage.py makemigrations --check --dry-run
        "$python" manage.py test tests.bff.checks tests.bff.browser_checks --noinput
        ;;
    controls) controls ;;
    storage) storage ;;
    all) controls; storage ;;
esac
