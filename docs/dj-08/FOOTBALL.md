# Football v1 · accepted facts and catalogue relationships

[Review packet](REVIEW_PACKET.md) · [Domain ownership](../dj-01/DOMAIN_MODEL.md) · [Catalogue contract](../dj-07/CATALOGUE.md) · [GF-A2](../ecosystem-amendments/2026-12-06/source/packs/greenfield/tasks/GF-A2.md)

## Identity and authority

Django football owns [canonical sports records](../../src/domains/football/models.py), accepted observations, aliases, squad history, editorial decisions and links. One public UUID identifies a parent `Entity` and its one concrete subtype. PostgreSQL checks that subtype at commit. The parent holds the provider reference inline. The unique key is `(provider, kind, source_id)`. Keep case and leading zeros in the opaque source ID. A name, provider revision, shirt number, catalogue slug or current team cannot change the UUID.

Use the same UUID when a club changes names or a person changes teams. Different providers can use the same numeric ID for different things. Do not merge records across namespaces by spelling. Hold suspected cross-provider duplicates for an explicit crosswalk before importing a second feed. Name resolution is exact after Unicode NFKC normalization, case folding and whitespace folding. Retain earlier accepted spellings and centrally reviewed aliases. Multiple matches require context or review. No per-feature alias lists.

- A country has a region. A competition has either a domestic country or a wider region. Domestic competitions participate in the country's region filter. A competition season has its own ordered calendar dates and belongs to one competition. It cannot reference a podcast season.
- A team is a club or a national side with a country. A club can name its current league. That field makes no claim about participation in an earlier season. A person may hold different roles, including simultaneous club and national appointments.
- A fixture may be a friendly without a season. A scheduled game can have undecided slots. Known participants must differ and both are required when live or finished. Event teams must belong to that fixture, including after participant changes. An event does not move between fixtures. Historical participation is not inferred from a player's present team.
- Goals, cards and substitutions require a team. A period marker can be neutral. Retraction keeps the ID, provenance and links but removes the incident from public reads. The source may reinstate it in a later revision, subject to manual overrides.

## Receiving a fact

The [typed port](../../src/domains/football/facts.py) is internal to Django. A future trusted adapter must verify its namespace and input, resolve typed references using `resolve`, supply a stable external ID per entity or incident and provide a monotonically ordered, nonnegative revision with an offset-aware source time. Resolve provider-local event keys into an unambiguous stable ID before delivery. Never derive one from a mutable minute, score or name. A provider without usable ordering or stable identity requires reconciliation before acceptance.

```python
from datetime import datetime
from domains.football.facts import EventData, Record
from domains.football.imports import accept, resolve
from domains.football.models import EventKind, Kind

fixture_id = resolve("league", Kind.FIXTURE, "game-7")
team_id = resolve("league", Kind.TEAM, "043")
source_time = datetime.fromisoformat("2026-07-01T15:10:00+01:00")
goal = EventData("Goal", fixture_id, EventKind.GOAL, 8, team_id)
event = accept("league", Record("game-7-goal-1", 1, source_time, goal))
```

[Ingest](../../src/domains/football/imports.py) serializes first delivery on a transaction-scoped PostgreSQL advisory lock and then locks the current row. The unique key is the final duplicate guard. Event writes lock the fixture before the incident. Distinguish the provider's source time, the observation receipt time and the fixture kickoff. Normalize instants to UTC. No programme clock, broadcast timestamp, replay offset or score is inferred.

| Delivery | Stored result |
|---|---|
| Same revision, source time and normalized facts | Return current identity and state, even on replay of an older accepted revision. No new history or intent. |
| Same revision with changed facts or time | `source_revision_conflict`. Preserve the accepted record. |
| Previously unseen lower revision | `stale_observation`. Hold for reconciliation. |
| Higher valid revision | Append an observation, advance the canonical version and write one local projection repair intent atomically. Record protected input separately from the editorial decision. |
| Invalid reference, illegal transition or inconsistent team | Roll back the record. Resolve missing parents before retry. Reconcile conflicts with the provider or reviewer. |
| Timeout or unavailable upstream | `pull` passes a five-second deadline to the adapter outside transactions. The adapter enforces it. The caller controls bounded retries. Public reads keep using committed data. |

Scheduled or postponed fixtures can proceed to live, finish directly after a missed update, be postponed, rescheduled or cancelled. Live fixtures may stay live, be postponed, finish or be cancelled. Finished and cancelled fixtures are terminal. Corrections to kickoff or names keep the same key. An incident correction uses the original event key and a new provider revision. An editorial correction uses a separate canonical version. Neither rewrites an older observation.

## Editorial decisions

Use the [live staff binding](../../src/config/football.py) and [commands](../../src/domains/football/editorial.py) inside the trusted application. Never accept a resolver, identity, grant, staff flag or source namespace from a client. The resolver locks the active user, appointment and individual `football.curate_football` grant, reloads the issuer's current `staff.action` proof and calls the existing capability policy for verified account, current staff group and recent reviewed MFA. Recovery and responder roles cannot curate. No grant is assigned by a migration.

Each command takes `Edit(entity_id, version, ticket)`. Reject a stale canonical version. Re-read after a lost response before retrying. An unchanged relationship or existing alias at the current version produces no new decision. A successful change records the actor UUID, ticket, action, entity, version, correlation UUID, time and scoped changes in the same transaction. Denials log a bounded event separately.

| Command | Effect |
|---|---|
| `correct` | Protect a name, fixture kickoff/status or incident minute/withdrawal. Other fields can still advance. `resume_source` releases one reviewed field to the latest retained observation under the same validation and transition rules. |
| `add_alias` | Add an accepted spelling. A source spelling blocked by a name override never becomes an alias automatically. |
| `transfer` | Lock the person. At the effective UTC instant close the previous interval and open the next for the same role and side class. Membership includes its start and excludes its end. Hold backdated or simultaneous conflicting transfers for review. Role changes and national call-ups do not overwrite club history. |
| `link` | Lock the platform show, resolve its catalogue authority and check the exact target and version. Require the same actor with independent football authority. Link or unlink a show or an episode. Reject wrong-show, unassigned, organization, archived and podcast season targets. Reject new links to withdrawn incidents. |

Only the UUID and the reviewed link cross into catalogue selection. No ownership, publication revision, entitlement, access grant, media location or follow is changed. Successful edits create the same local repair intent as imports. The current DJ-04/05 registry has no football message. No worker, transport binding, externally writable callback or production scheduler is enabled.

## Browse and filter

The [selectors](../../src/domains/football/selectors.py) and [v1 projections](../../src/api/v1/football.py) are application interfaces. Bind `viewer` to the authenticated principal and project only the selector's result. Product HTTP routes remain gated on reviewed resource-bound credentials, as in DJ-07. No OpenAPI surface or historical URL changes here.

```python
from api.v1 import catalogue, football
from domains.content import selectors as content
from domains.football.selectors import Feed, detail, linked, page, resolve_alias

fixture = detail(Kind.FIXTURE, fixture_id)
card = football.document(fixture) if fixture else None
games = football.collection(page(Feed(Kind.FIXTURE, team_id=team_id), viewer=viewer))
team = resolve_alias(Feed(Kind.TEAM, alias="United", country_id=country_id))
episodes = catalogue.collection(
    linked(team_id, content.Feed("episode", show_id), viewer=viewer)
)
```

Each card has `id`, `kind` and `name`. Fields below are in addition to these. All kinds accept an exact `alias` filter. Unknown combinations fail closed.

| Kind | Filters | Other public fields |
|---|---|---|
| `region` | — | — |
| `country` | `region_id` | `region_id` |
| `competition` | `region_id`, `country_id` | `region_id`, `country_id` |
| `competitionseason` | `competition_id` | `competition_id`, `starts_on`, `ends_on` |
| `team` | `country_id`, `side`, `competition_id` for the current league | `country_id`, `side`, `league_id` |
| `person` | `country_id`, `team_id`, `role`, `as_of` for membership at an instant | `country_id` |
| `fixture` | `competition_id`, `season_id`, `team_id` on either side, `status`, `since` inclusive and `until` exclusive on kickoff | `season_id`, `home_id`, `away_id`, `kickoff`, `status` |
| `matchevent` | `fixture_id`, `team_id`, `person_id` | `fixture_id`, `team_id`, `person_id`, `event_kind`, `minute` |

Use `detail` for an exact kind and UUID. Missing and withdrawn results both return `None`. `resolve_alias` looks at most two rows and raises `ambiguous_alias` if the context is insufficient. Public cards omit grant, provider, alias, source revision, audit, override and repair data.

Pages contain `results` and `next_cursor`. Default 25, maximum 100. Traverse newest first by immutable `(created_at, UUID)` with the first page's upper time bound. The signed cursor binds viewer, filters, order, size and a 15-minute lifetime. A roster defaults to the first page's instant. Re-evaluate current corrections and withdrawals on each page. A traversal fixes the position and upper time bound, without promising a snapshot of mutable attributes. Reject tampered, expired or mismatched cursors.

`linked` narrows DJ-07's public show or show-scoped episode feed with a typed subquery. Its cursor also binds the football UUID. The content owner applies publication, parent state, visibility, timing and withdrawal rules on every page. Draft and members-only records cannot appear via a link. Detail, filtered page including serialization, roster lookup and linked episode page each fit one SQL query in the PostgreSQL fixtures. Production latency and capacity require measurement.

Future HTTP adapters must follow [ADR 0003](../adr/0003-http-and-compatibility.md), including 400 for invalid filters, sizes or cursors, 404 for hidden objects, 428/412 for missing or stale edit preconditions and 409 for unresolved conflicts. No raw database errors or provider records should reach a client.

## Migration, retention and handoff

Use the [DJ-00 inventory](../dj-00/inventory.json), [historical route inventory](../dj-00/routes.json) and original approved reference to prepare the DJ-23 crosswalk. No live data or historical migrations were imported.

| Historical concept | Reconciliation rule |
|---|---|
| `region.Region`, `region.Country`, `leagues.League` | Preserve codes, old IDs, issued slugs, names and short forms. The legacy `League.region` FK actually points to Country. Resolve the country first. Use regional scope only for a verified wider competition. Hold null or conflicting geography. |
| `leagues.Campaign`, `match.Match` | Determine the competition from reconciled match references before allocating a season UUID. Keep campaigns for separate competitions distinct. Require verified kickoff offset, participant IDs and lifecycle state. Hold conflicting dates, unknown zone, impossible teams and ambiguous season membership. |
| `clubs.Team`, `persons.Player`, `persons.Staff` | Keep team codes, reviewed primary league, names, aliases and country. Resolve club versus national identity explicitly. Map confirmed persons and role periods, including simultaneous national appointments. Preserve additional nationalities and unresolved team or role history in the crosswalk. Never infer dates, merge people by name or publish injury, fitness or private personal data. |
| `match.Event` and related statistics | Preserve the provider key, match and source revision. A historical aggregate is insufficient to infer individual scorers, times or incidents. Retain unmatched statistics and ambiguous corrections for reconciliation. |
| Podcast and episode sports associations | Resolve DJ-07 show/episode UUIDs first. Preserve each typed edge independently. A chapter timestamp, observed match event and inferred entity mention remain different claims. DJ-16 and DJ-22C own later transcript enrichment. |

Keep historical dashboard `persons/` and `regions/` callers, including nested country, league and team routes, behind their existing authorization policy until compatibility is reviewed. An operator route cannot be redirected to a public card. DJ-23 must inventory active clients, rehearse repeatable backfill on an isolated restore and reconcile keys, issued URLs, counts, foreign keys, time zones, joins, withdrawals and denials before a verified switch. Keep one writer per cohort. Preserve source, mappings and aliases until DJ-26 authorizes retirement.

Limit public use to verified, publishable football metadata. Don't send raw provider bodies, credentials, private personnel records or commercial decisions into the port. Normal application writes cannot rewrite observation, correction or repair evidence. Restrict evidence reads to authorized operators, audit such access and apply [ADR 0004](../adr/0004-data-lifecycle.md). Retain public aliases through the approved compatibility window. Before real feeds, agree licensing, retention, lawful withdrawal, restricted purge and downstream invalidation with the responsible owners. An incident withdrawal immediately hides it here. Future projection owners must also purge stale copies and reconcile acknowledgements. These tables do not implement third-party erasure or operational backup expiry.
