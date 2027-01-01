#!/bin/sh
# The approved provider patch is installed only into this disposable environment.
set -eu
cd "$(dirname "$0")/.."
case "${1:-all}" in
    all|controls|storage|bff|staff|lifecycle) ;;
    *) echo "Usage: check-mfa.sh [all|controls|storage|bff|staff|lifecycle]" >&2; exit 2 ;;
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
    lifecycle)
        export DJANGO_SETTINGS_MODULE=tests.staff_access.settings
        "$python" -m pip check
        "$python" -m mypy --config-file tests/bff/mypy.ini domains/identity/lifecycle.py domains/identity/erasure_view.py tests/oidc_toolkit/lifecycle.py
        "$python" manage.py check --database default
        "$python" manage.py makemigrations --check --dry-run
        "$python" manage.py test tests.lifecycle.checks --noinput
        ;;
    staff)
        export DJANGO_SETTINGS_MODULE=tests.staff_access.settings
        "$python" -m pip check
        "$python" -m mypy --config-file tests/bff/mypy.ini tests/staff_access/issuer.py \
            tests/staff_access/views.py tests/staff_access/urls.py domains/identity/staff.py domains/identity/admin.py
        "$python" manage.py check --database default
        "$python" manage.py makemigrations --check --dry-run
        staff_modules=domains.identity.staff,domains.identity.admin,tests.staff_access.issuer,tests.staff_access.views
        "$python" -m coverage run --data-file "$evidence/.coverage" --source "$staff_modules" \
            manage.py test tests.staff_access.checks tests.staff_access.browser_checks --noinput
        "$python" -m coverage report --data-file "$evidence/.coverage"
        ;;
    bff)
        export DJANGO_SETTINGS_MODULE=tests.bff.settings
        "$python" -m pip check
        "$python" -m mypy --config-file tests/bff/mypy.ini tests/bff/application.py \
            tests/bff/client.py tests/bff/guest.py tests/bff/issuer.py tests/bff/routes.py tests/bff/server.py
        "$python" manage.py check --database default
        "$python" manage.py makemigrations --check --dry-run
        "$python" manage.py test tests.bff.checks tests.bff.browser_checks \
            tests.bff.library_checks --noinput
        ;;
    controls) controls ;;
    storage) storage ;;
    all) controls; storage ;;
esac
