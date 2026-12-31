# Catalogue v1 — editorial contract and migration map

[DJ-07 review](REVIEW_PACKET.md) · [Domain model](../dj-01/DOMAIN_MODEL.md) · [Identity and tenancy](../adr/0002-identity-and-tenancy.md) · [HTTP conventions](../adr/0003-http-and-compatibility.md) · [Lifecycle](../adr/0004-data-lifecycle.md)

## Authority and write boundary

In Django, a [`Show`](../../src/domains/content/models.py) represents one podcast. A season belongs to one show. An episode references a show and optionally a season in that same show. PostgreSQL enforces the composite foreign key even for bulk inserts. Keys, issued slugs, ownership and parentage are fixed. A season slug, number and position each belong to its show. Show and episode slugs are unique within their respective types. Use lower-case ASCII letters and digits with single separating hyphens for new slugs.

`create_platform` is an explicitly platform-scoped operation. Organization and unassigned rows cannot use that path to gain publication authority. DJ-11 will own stewardship, membership and transfers. A network association never conveys edit permission.

The [platform adapter](../../src/config/catalogue.py) binds the issuer's live proof lookup in the application layer. The qualified staff test starts with a real Admin grant for `staff.action`. Reload the same provider proof during the write and require the current verified active account, staff tenure, reviewed factor, role group, entry capability and recent MFA. Exclude emergency appointments. Require the separately assigned, direct `content.publish_catalogue` permission. Neither an operator flag nor a client-supplied actor, proof, role or organization can establish this authority. The permission exists after migration and is granted to nobody by the migration.

[Draft types](../../src/domains/content/commands.py) and [service commands](../../src/domains/content/services.py) are internal Python interfaces. The application supplies the editor resolver. Never accept one from a request. Resolve an existing record into `Target(show_id, kind, object_id, version)` using the caller's expected version and authorized scope. For an existing show, lock the show, then the editor's account, tenure and permission, then the child. An authorized actor can operate across platform shows. A target in another show fails even if the editor can manage both.

| Command | Preconditions | Committed outcome |
| --- | --- | --- |
| `create_platform(editor, draft, key=…)` | A `ShowDraft`, `SeasonDraft` or `EpisodeDraft` and a UUID retry key. Validate the selected show and optional season. | Draft version 1. The same authorized actor and key can retrieve the same object. A changed request conflicts. A different editor cannot replay another actor's receipt. Keys are reserved across all three create operations for the life of the receipt. |
| `replace_draft` | Exact draft version, unchanged type, slug and parent keys. | Replace editable fields, increment once. Return a conflict on a stale version. |
| `release` | Current draft, published parents, valid timing and an explicit nonzero rights ticket from the authorized publisher. | Publish immediately or record a future `Schedule`. Each decision binds the publisher's rights attestation to that revision. The ticket records the editorial decision. There is no external rights registry lookup. |
| `cancel` | Current scheduled revision. | Clear the schedule and return to draft. Earlier deliveries cannot release a replacement draft. |
| `release_due` | The exact scheduled revision is due. Recheck its digest, original actor, tenure, direct grant and current parents. | Publish once. A duplicate or superseded delivery is inert. A lost authorization leaves the schedule held. |
| `archive` | A published item with no published or scheduled children. | Withdraw from discovery immediately. Work from episodes towards the parent when withdrawing a show. |
| `restore` | Explicit action on an archived item. | Return to draft with the original public identifier and slug. Publication requires a new rights decision. |

A successful mutation records its revision and canonical field digest with restricted evidence of action, actor, appointment, permission grant, time, correlation UUID and any review ticket. The local transactional outbox stores a `PublicationIntent` for each publication or withdrawal. The linked revision supplies the aggregate, version and state. These writes roll back together. No payload contains a credential. The [approved registry](../../contracts/v1/registry.json) defines no catalogue event. The local intent has no second dispatcher, delivery policy or wire encoding. Any future distribution needs a reviewed contract and the DJ-05 delivery path. Read current database state until that exists.

## Timing and recovery

Use aware instants. A schedule requires its local offset plus an IANA zone, including during an overlap. The zone must yield the supplied offset at that instant. Nonexistent times and past schedules fail. Persist the instant in UTC and keep the original zone while scheduled. The actual publication timestamp records when the service acted. It never backdates a late tick.

- A public episode needs a public availability instant to leave draft. An optional premium instant must precede it. The premium window includes its start and ends just before the public instant.
- Members and entitlement episodes require a premium instant and exclude a public instant. They never enter the public projection. Plan-based publication and scheduling fail closed pending the DJ-12 association check. Drafts can capture future plan intent.
- `window(episode_id)` reports editorial timing as `closed`, `premium` or `public`. DJ-12 must evaluate protected actions separately. Topics never grant access. No result supplies a stream, download, advertisement, live participation right or media token.

To exercise a single tick in the qualified Django environment, select the intended settings and dedicated database role, then run `python -m config.publish_catalogue` from `src/`. The [runner](../../src/config/publish_catalogue.py) scans scheduled rows in bounded pages and commits each decision independently. It works through held rows, reports totals and exits nonzero when review is needed. Check the original publisher's eligibility, cancel a held schedule with current authority and issue a fresh decision. Regranting a removed permission does not authorize the old schedule. After a database failure, retry the tick. No scheduler was installed in a deployed environment. The normal profile keeps privileged activation closed and the lightweight Celery roles retain their broker-only responsibilities.

## V1 reads and query budgets

[Selectors](../../src/domains/content/selectors.py) supply only current published public metadata to [v1 serializers](../../src/api/v1/catalogue.py). The examples below run inside a trusted application boundary. Bind `viewer` to the authenticated principal. Use `Feed("show")`, `Feed("season", show_id)` or `Feed("episode", show_id, season_id)`. Omit `season_id` for the full show.

```python
feed = Feed("episode", show_id)
result = collection(page(feed, viewer=viewer_id, size=25, cursor=cursor))
episode = detail(feed, episode_id)
metadata = document(episode) if episode is not None else None
```

- `detail` accepts a UUID object for ID lookup or a string for slug lookup. Missing, hidden and wrong-show results are indistinguishable. Serialize only the already filtered result. Pass no raw model from an unscoped query into a serializer.
- Cards contain `id`, `title`, `slug` and `published_at`. Show cards add language, explicit flag and primary editorial topic slug. Seasons add show ID, optional number and position. Episode cards add show and optional season IDs, number, type, explicit flag, optional duration in milliseconds and primary topic slug. Details add description, plus the applicable subtitle, show website or episode public availability time. No nested episode or follower lists, operator evidence, paid links or delivery URLs.
- `collection` returns `{"results": [], "next_cursor": null}` at exhaustion. Use 25 items by default and at most 100. A signed cursor expires 15 minutes after the first page and binds the viewer, feed kind, show, season, size, ordering and first-page upper time bound. The viewer UUID is hashed in the binding. Continue in descending `(published_at, id)` order and fetch one extra row. Withdrawals take effect immediately. Later releases do not enter an existing traversal. Invalid size, filters or cursors raise `InvalidPage` with a stable code.
- No product HTTP route or grant has been activated. The contract here defines the v1 application projection. Future HTTP adapters must follow ADR 0003, require resource-bound access tokens, reauthorize each operation, hide unauthorized targets, validate strong `If-Match` on edits and pass the retry key on create. Use 400 for invalid cursors or sizes, 428 for absent preconditions, 412 for stale versions and 409 for conflicting operations or invalid transitions. Grant and resource registration requires its own review. Existing OpenAPI paths stay unchanged.

| Lookup | PostgreSQL access path and budget |
| --- | --- |
| Published show, season and episode pages | One SELECT including projections. `show_feed`, `season_feed` and `episode_feed` lead with equality filters then descending publication and UUID. Check parent publication and release time in SQL. Join topics for cards and avoid per-row queries. A season subfilter may discard other episode rows. |
| UUID or slug detail | One SELECT. Use the primary key or issued slug, with `(show_id, slug)` for seasons. Recheck all visibility conditions. |
| Scheduler | A keyset scan per type uses `(status, scheduled_for, id)` with a default batch of 50, maximum 100. Short, independent locked transactions reload the approved versions. |
| Publication proof | Unique `(kind, object_id, version)` revision lookup with one-to-one audit. Duplicate actor and retry-key combinations cannot create another receipt. |

These are query shapes and test budgets. DJ-25 should run `EXPLAIN (ANALYZE, BUFFERS)` on realistic restored distributions, especially the season subfilter, late release windows and dense publication ties. Keep production latency and capacity claims separate.

## SF-06 migration and API compatibility

[Historical registry](../dj-00/inventory.json) · [Routes](../dj-00/routes.json) · [Observed responses](../dj-00/fixtures/http.json) · [Domain matrix](../dj-00/DOMAIN-MATRIX.md). The source is the approved `9c7c94e` snapshot. DJ-23 owns the restricted crosswalk and ETL. Preserve raw keys and source/target UUID pairs independently of slugs.

| Source | Target and reconciliation rule |
| --- | --- |
| `podcasts.Podcast` | Keep the root UUID and issued slug on `Show`. Map title, subtitle, description, language, explicit flag, website, publication and creation/update times. Resolve parent and structure before classifying a child. Require explicit platform authority or verified creator stewardship. Hold unknown ownership. |
| `podcasts.Season` and child podcasts | Prefer the existing Season UUID. Resolve `legacy_podcast` and original parent IDs to one show and one season. Preserve the old child UUID and slug as compatibility inputs. Preserve number, position, title, description and publication time. Hold competing child links, duplicate positions or numbers and sibling slug collisions. |
| `podcasts.Episode` | Keep ID and issued UUID slug separately. Resolve `podcast` and optional `season` through the crosswalk. Reject orphans and cross-show links. Carry title, subtitle, description, number, type, explicit flag, status and dates. Convert `duration_seconds` and `preview_duration_seconds` to bounded integer milliseconds exactly once. Preserve unknown duration. |
| `visibility`, `premium_available_at`, `public_available_at`, `required_plan` | Reconcile explicit instants against `public_release_date`, `exclusive` and `early_access_hours`. Hold ambiguous time zones, conflicting flags, missing rights and unresolved plans. Preserve the original required plan for DJ-12. No automatic publication on import. |
| Categories, tags, hosts, teams, players, countries, regions, competitions and matches | Map a reviewed primary editorial topic where possible. Preserve all remaining relationships in the source crosswalk for DJ-08 typed football links, DJ-11 credits and DJ-18 discovery. Never coerce an entity or paid tier to an access-granting tag. |
| Subscribers, view counts, trend scores, assets, variants and playback | DJ-15 owns follow edges and aggregate counts, DJ-19 analytics, DJ-18 ranking, DJ-09 deterministic approved artwork and asset selection, DJ-14 progress. Keep IDs for reconciliation. Omit unavailable enrichments. Never substitute zero for an unknown count. |

Preserve legacy `GET /api/rest/web/apps/podcast/{slug}/`, its `episodes/` collection and `episode/{slug}/` through the compatibility decision for deployed callers. The proposed v1 destinations are `GET /api/v1/shows/{id}/` and `GET /api/v1/episodes/{id}/` with typed collection scopes. A legacy child URL must resolve through the reviewed bridge. Preserve noncanonical issued URLs through aliases before switching. The historical paid-detail example exposes locked metadata. This first public projection hides that object until the commercial policy and any compatibility adapter authorize the disclosure. It cannot replace that caller yet.

DJ-23 must expand mappings on an isolated source restore, backfill in restartable batches, compare UUIDs, URLs, row totals, publication states and denied responses, reconcile each unresolved relationship and rehearse reversal. Keep writes on one owner per cohort. Switch only verified consumers, recheck after switching and retain the source and aliases until DJ-26 authorizes retirement. No legacy application or migration is a dependency of this schema.
