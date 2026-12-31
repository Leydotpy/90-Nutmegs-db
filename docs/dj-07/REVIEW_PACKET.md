# DJ-07 review packet — Podcast, season and episode domain

31 December 2026 · READY_FOR_REVIEW · `rewrite/django-greenfield`

**Review decision requested** — Accept the catalogue service, local release scheduler, PostgreSQL guards and v1 metadata projections. [Contract, query plans and legacy field map](CATALOGUE.md) · [Implementation tracker](../../IMPLEMENTATION_TRACKER.md)

## Scope and decisions

The reviewer approved [DJ-06 at 4125193](https://github.com/Leydotpy/90-Nutmegs-db/commit/412519312b81c5602203b737a5c4d9a4448e8443) and requested the next concern. The dependency graph made only DJ-07 eligible. [Intake d3718d0](https://github.com/Leydotpy/90-Nutmegs-db/commit/d3718d0bd11e8eb74e81c97d36e038d01c16622f) records both decisions. [Candidate diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/412519312b81c5602203b737a5c4d9a4448e8443...6dbcea0cd3a2934a54f55d450d00be8382326178) · [Brief](../../agents/DJ-07_podcast_season_and_episode_domain.md)

The design follows the [approved ownership rules](../dj-01/DOMAIN_MODEL.md), ADRs 0002–0004 and [GF-A4](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A4.md). Django owns editorial state and rights decisions. A future DJ-21 verified recording may create a draft through the content boundary. The recording itself cannot authorize publication. No media plane, Rust processor, external provider or sponsor decision participates in ordinary editorial work. EC-ADR-10 through EC-ADR-19 remain proposals. The service contracts, activation decisions and prior evidence remain unchanged.

[SF-06](https://github.com/Leydotpy/90-Nutmegs-db/blob/9c7c94e595c127f035e5a5a5043f5e22df627bf6/agents/SF-06_podcast_content_sports_metadata.md) maps to Part I §§8–9, §37 and §50 phase 4, and Part II §4. DJ-07 retains identifiers, hierarchy, editorial taxonomy and explicit windows. DJ-08 owns structured football links. DJ-23 owns data movement and deployed caller reconciliation. The target never imports the historical runtime.

## Changed files and acceptance evidence

| Requirement | Implementation and checks |
| --- | --- |
| A single canonical podcast, season and episode owner | [App registration](../../src/config/settings/base.py), [content package](../../src/domains/content/__init__.py), [models](../../src/domains/content/models.py) and [migrations](../../src/domains/content/migrations). [Isolation](../../src/tests/test_isolation.py) checks the target source path and independent graph. [Schema inventory](../../src/tests/test_identity.py) checks the exact new tables alongside the previous tables and identity FKs. |
| Ownership, publication and retries | [Command types](../../src/domains/content/commands.py) and [services](../../src/domains/content/services.py). [Catalogue tests](../../src/tests/test_catalogue.py) cover scoped create retries, stale edits, invalid transitions, immutable URLs, required rights evidence, parent checks, archive, restore and concurrent writers. No unassigned or organization row acquires platform authority. |
| Cross-show integrity | Exercise service rejection, a direct bulk insert across shows, attempted reparenting, duplicate sibling slugs and valid repeated season slugs in separate shows. A composite PostgreSQL FK protects the relationship. |
| Scheduling and privilege loss | [Platform adapter](../../src/config/catalogue.py), [scheduler tick](../../src/config/publish_catalogue.py) and [redacted denial logging](../../src/config/telemetry.py). Test gaps, offsets during a repeated hour, cancellation, duplicate delivery, held rows, atomic rollback and two concurrent deliveries of one approval. [Staff qualification](../../src/tests/staff_access/checks.py) exercises current MFA-backed authority, direct permission, revocation, regrant and an independently valid release. |
| Premium timing and commercial boundaries | Test premium-to-public opening at the exact boundary, members and entitlement exclusions, withheld plan publication and an editorial topic named “members” that confers no access. |
| Retrieval, pagination and cost | [Selectors](../../src/domains/content/selectors.py) and [v1 serializers](../../src/api/v1/catalogue.py). Test UUID and slug lookups, hidden ancestors and releases, equal timestamps, a new publication between pages, empty pages, altered or expired cursors and changes to viewer, scope or page size. The tests assert one query per page and per detail including serialization. |
| API compatibility and migration | The [compatibility table](CATALOGUE.md#sf-06-migration-and-api-compatibility) maps source columns, old URLs, pending aliases and held records. No business endpoint is activated. Public OpenAPI, issuer routes and DJ-04/05 transport definitions are unchanged. |

The [catalogue contract](CATALOGUE.md) and this packet are evidence. Only the implementation tracker records execution state. The validation script used temporary diagnostic output to inspect the Django-generated schema and formatting. Its final bytes match the reviewed base.

## Validation

The selected Cloud machine failed to start. Validation used repository checkouts and disposable services on GitHub Actions. No engineer's local working tree was changed. The workflows and project configuration pin CPython 3.14.8, uv 0.12.23, Django 5.2.20, PostgreSQL 17.12 and Valkey 8.1.12. The qualified profiles retain Django OAuth Toolkit 3.4.1, django-allauth 65.23.1 and the separately pinned recovery wheel from ADR 0009.

| GitHub evidence | Commands from `src/` | Exit and observations |
| --- | --- | --- |
| [Greenfield Django](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53044553362) · `6dbcea0` | `./scripts/check.sh` | Exit 0. 144 tests including 18 catalogue tests. 80% total statement coverage. Content services reached 95%, selectors 97% and v1 serializers 100%. Format, lint, types, import boundaries, contract compatibility, a fresh PostgreSQL schema, migration drift, OpenAPI comparison, both dependency audits and the scoped secret scan passed. |
| Same run | `docker compose --profile jobs --env-file .env.example config --quiet` and [runtime build commands](../../.github/workflows/django-greenfield.yml) | Exit 0. Web, worker and events images, transport isolation, health before migration, outage and recovery. |
| [Issuer](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53009086506) · `8e1758a` | `./scripts/check-issuer.sh` | Exit 0. 4 deadline and 13 protocol tests, including the credential boundary. |
| [MFA, SSO and staff](https://github.com/Leydotpy/90-Nutmegs-db/actions/runs/53009086538) · `8e1758a` | `./scripts/check-mfa.sh` with `controls`, `storage`, `bff`, `staff` and `lifecycle` in separate steps | Each exited 0. Respectively 11, 10, 15, 18 and 5 tests. The staff run includes one new editorial authorization and scheduler test. |

**220 tests passed without skips.** The workflows have different path filters. The issuer and staff results are from the indicated earlier revision. The [remaining diff](https://github.com/Leydotpy/90-Nutmegs-db/compare/8e1758a44b5d7ad9e73cca4a4b6524bb559bc8ce...6dbcea0cd3a2934a54f55d450d00be8382326178) narrows how scheduling IDs are derived, guards migration reversal, updates the tests and restores the baseline check script. The final application run covers those changes. No issuer, account, staff authorization or routing change followed the qualification run.

Intermediate runs caught the missing initial migration, an incomplete formatter edit, style and type errors and two stale schema inventories. The inventories still require exact matches. The new migration check also verifies the app origin and isolated dependency graph. CI ran `git diff --check` against the final push base as part of the script. A separate whole-concern check examined additions for whitespace errors and conflict markers. The local fixtures use synthetic editorial authority for service isolation. The separate integrated staff case uses PostgreSQL, real issuer grants, a reviewed factor, actual Django permissions and a simulated future clock. The normal application coverage report excludes execution in that separate profile. No production credentials were exercised.

## Reviewer verification

Use a clean checkout of the tested candidate or its documentation handoff. Supply Docker Compose, uv 0.12.23, Python 3.14.8 and Chrome or Chromium. Use a disposable PostgreSQL volume and local synthetic data only.

```sh
git diff --check 412519312b81c5602203b737a5c4d9a4448e8443 HEAD
cd src
cp -n .env.example .env
docker compose --profile jobs up -d --wait db cache broker
set -a
. ./.env
set +a
uv python install 3.14.8
CONTRACT_BASE_REV=412519312b81c5602203b737a5c4d9a4448e8443 ./scripts/check.sh
uv run --locked --group jobs python manage.py test tests.test_catalogue --settings=config.settings.test -v 2
./scripts/check-issuer.sh
./scripts/check-mfa.sh controls
./scripts/check-mfa.sh storage
./scripts/check-mfa.sh bff
./scripts/check-mfa.sh staff
./scripts/check-mfa.sh lifecycle
docker compose --profile jobs down
```

1. Confirm the database rejects a mismatched `(show_id, season_id)`, even for bulk insertion. Check that duplicate season slugs are valid only across different shows.
2. Inspect `test_concurrent_delivery_has_one_publication_and_one_intent`. Two requests for one due revision must return one success and one no-op. A rolled-back publication must leave no visibility intent.
3. Check `EditorialAuthorityChecks` in the staff run. Revoking and regranting the publisher permission must leave the original schedule held. The later valid approval publishes once and a repeat tick publishes nothing.
4. In the page tests, check the single-query assertions, rejection of a cursor from another viewer or show and absence of protected records. Inspect the two release instants and the daylight-saving overlap.
5. Inspect the empty-schema reversal and reapplication, then the blocked populated reversal. Verify the original identity FK assertions still run. The [hosted workflow](../../.github/workflows/django-greenfield.yml) provides the image smoke commands.

## Migration, operations and rollback

Apply the three content migrations in order with the schema writer. They create only the new catalogue tables, guards, indexes and constraints. They have no dependency on historical migrations. `0002` installs the composite FK, immutable identities, permitted transitions and append-only evidence guards. `0003` scopes season slugs to their show and checks positive ordinals. On an empty, isolated database the complete chain can be reversed. Once a show, topic or revision exists, rollback refuses to remove the namespace and guards. Stop the publication tick and roll back the application while retaining the data. Reconcile revisions and held work before a forward repair. Do not delete history, republish withdrawn content or replay a stale approval.

Keep audit and rights references restricted to authorized operators. Provision the least database privileges for each command and deny arbitrary direct catalogue writes. Privileged audit follows ADR 0004. Production retention roles, operational alerts and restore drills remain with DJ-25. Before any external publication fan-out, qualify the event contract with the service owners and human reviewer. DJ-24 still requires real service evidence, and DJ-26 owns activation and release approval. No live rollout, customer data, processor, media grant, frontend repository or deployment change was involved.

**Programme position** — DJ-00 through DJ-06 and DJ-06A through DJ-06H have human approval. DJ-07 awaits review. The 25 unstarted concerns are DJ-08 through DJ-21, DJ-22A through DJ-22F, DJ-22 and DJ-23 through DJ-26. Approval of this concern unlocks DJ-08 and DJ-09.

**Human review** — Pending in the implementation tracker.
