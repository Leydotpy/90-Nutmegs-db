# ADR 0001 · Runtime and source isolation

**Proposed for DJ-01 review · 26 November 2026.**

The future application needs a supported Django/DRF combination with a real PostgreSQL driver and a path to the selected native identity stack. The legacy environment and its lock describe a different product runtime. Install and test the target independently.

## Runtime decision

| Component | Selected line and version exercised on Linux x86-64 | Basis |
|---|---|---|
| CPython | 3.14, exercised at 3.14.8 | Upstream bug-fix support, scheduled EOL October 2030. All four Python distributions below declare 3.14 compatibility. [Python support calendar](https://devguide.python.org/versions/) |
| Django | 5.2 LTS, 5.2.19 | Extended security support through April 2028. The selected DRF and allauth releases declare support for 5.2. This gives DJ-02 a longer security window than 6.1. [Django support table](https://www.djangoproject.com/download/) |
| Django REST Framework | 3.18, 3.18.3 | Its release metadata accepts Django 5.2 and Python 3.14. [PyPI release](https://pypi.org/project/djangorestframework/3.18.3/) |
| psycopg | 3.3, 3.3.9 with matching binary wheel | Tested both dependency resolution and a Django connection to PostgreSQL. [PyPI release](https://pypi.org/project/psycopg/3.3.9/) |
| PostgreSQL | 17, 17.12 | Supported through 8 November 2029. Provides transactional constraints, Unicode-aware canonicalization and row locking needed by this design. [PostgreSQL support policy](https://www.postgresql.org/support/versioning/) |
| django-allauth | 65.23.0 as the qualification baseline | The release declares Django 5.2, Python 3.14 and OIDC, MFA and social extras. These installed together. DJ-06D owns the real issuer qualification. [PyPI release](https://pypi.org/project/django-allauth/65.23.0/) · [Allauth release notes](https://docs.allauth.org/en/latest/release-notes/recent.html) |

DJ-02 records exact tested dependencies and Python in a fresh lock. DJ-03 verifies patched versions and role profiles before enabling features. Stay current on security fixes within the chosen lines and exercise the suite on each upgrade. Revisit Django before the end of extended support. Choosing a newer interpreter, framework or database major would require rerunning the same dependency, schema and identity qualification. Redis/Valkey is a disposable cache. Select its actual service/version in DJ-03. Broka, pycflare and worker versions require their own capability evidence in DJ-04/09/24.

A clean disposable environment resolved allauth with `idp-oidc,mfa,socialaccount`, DRF and psycopg. The Django database backend connected to PostgreSQL 17.12 over a private local socket. Temporary table checks covered email uniqueness, Unicode normalization and same-show season references. No application model, migration or token issuer was installed in that database. [Reproduction and limits](../dj-01/REVIEW_PACKET.md)

## Layout and process boundaries

```text
src/                       target project and build context, beginning in DJ-02
  pyproject.toml           target dependencies and tool settings
  uv.lock                  target lock
  manage.py                target management entry point
  config/                  settings, URLs, ASGI/WSGI and adapter wiring
  api/v1/                  HTTP contracts and entry points
  workflows/               use cases spanning multiple owners
  domains/                 apps and modules added by their owning DJ concern
  integrations/            provider adapters implementing typed ports
  shared/                  small immutable types, ports, clocks and errors
  tests/                   target tests, PostgreSQL fixtures and boundary checks
contracts/                 versioned product and integration specifications
tools/legacy_migration/    separately invoked extraction and reconciliation in DJ-23
app/                       historical source at the SF-06 reference
```

DJ-02 runs from `src/` against its own virtual environment, settings, DB name, role, migration table and lock. Web and worker images use a target-only build context. Never include the repository root, legacy `app/`, its settings, migrations or optional ML dependencies on target import paths. CI must exercise clean setup, check actual module origins and migrate a fresh PostgreSQL DB with the custom user selected first. Architecture checks should inspect domain imports and the migration graph. Django app labels and test discovery must resolve the target alone.

Keep a modular Django control plane. Give HTTP, dispatcher, inbox consumer, scheduler and one-off migrations separate process roles where required. Only the migration role gets DDL access in deployment. Heavy audio/video/ML and live signalling run in separately deployed services with bounded resources. Postgres owns state, and a cache miss always permits an authoritative decision or a safe denial. The additional operational isolation is preferable to coupling web availability to a media job or a provider outage.

DJ-02 creates only the required bootstrap packages. The [domain model](../dj-01/DOMAIN_MODEL.md) describes eventual ownership, not a list of directories to generate. Rollback of this design is a superseding ADR. After bootstrap, a change of runtime or DB major requires a tested lock/image and a schema-compatible rollback or a rehearsed independent database restore.
