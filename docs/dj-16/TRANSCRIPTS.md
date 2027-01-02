# DJ-16 · Publishing and reading accessible episode text

[Library of editorial commands](../../src/domains/transcripts/editorial.py) · [Worker result checks](../../src/domains/transcripts/jobs.py) · [Isolated Listener OpenAPI](../../contracts/transcripts/v1/openapi.yaml)

Django owns drafts, human review, language, release decisions and access. DJ-09 remains authoritative for original and output bytes. DJ-10 owns scheduling, attempts and completion. Speech and AI workers perform inference in their own environments. This profile is disabled in the deployed URL configuration. It ships no inference package, live processor, credentials or storage reader.

## Edit and review

1. Bind the exact episode target and its current DJ-09 master UUID. The episode, show, storage partition, tenant generation, episode revision, verified master role and media duration must agree. A newer registered revision of that asset prevents the old revision from being served or reused. The profile accepts verified audio or video for human work.
2. Use the server's live [platform media editor](../../src/config/media.py) or [Studio binding](../../src/config/transcripts.py). The latter checks the current organization and stewardship, DJ-11 Studio edit or publish authority and the approved master for the actual publication ticket. A bare user ID, permissions in a payload, a listener grant or an unrelated media upload cannot confer editorial rights.
3. Call `editorial.draft` with the expected edition version, language tag and a validated body. The first expected version is zero. All decisions or new revisions advance the episode edition under a lock. Read the returned revision number or the version from `editorial.review`. On `stale_version` re-read the current state before deciding whether to issue a new edit. Every correction is another immutable revision. Supply `previous` to link an edit to the earlier draft or publication. Its source, language, track and canonical parent must match.
4. A publisher inspects `editorial.review` and calls `editorial.decide` with a fresh grant, exact draft UUID, current expected version and explicit `approve` boolean. The reviewer must differ from the author. Generated work always enters review as a draft. Rejection retires the draft. Acceptance requires a published show and episode. The preceding approved version stays visible during editing.
5. A translation or summary must name the current approved transcript UUID on the same master. Translation uses a different language and preserves every segment's start and end. Corrections retain the canonical reference. A new approved transcript retires its predecessor and marks dependent drafts and publications stale in the same transaction. Resubmit against the new version. `editorial.withdraw` immediately hides a published revision and affected dependants.

### Transaction and retry rules

Use the supplied commands in [editorial.py](../../src/domains/transcripts/editorial.py) and [jobs.py](../../src/domains/transcripts/jobs.py). They acquire the show and, where applicable, stewardship and authority locks before the episode, the verified source and the edition. Result application then locks the request. Keep the grant reload and policy callbacks local. A validation failure rolls the command back. On a lock failure retry the entire command within a bounded budget after reloading authority. Never retry a revision conflict by silently replacing the caller's expected version.

For example, entering a transcript on a new edition at expected version 0 gives revision number 1. Approval at version 1 returns version 2. A draft correction at version 2 gets number 3. Readers keep seeing revision 1 until a different publisher approves revision 3. Decisions also increment the edition version, so revision numbers can have gaps. Use the current review version even when inspecting an older translation draft.

### Content format

Use a canonical language tag with a two- or three-letter lowercase primary language, optional title-case script and optional uppercase two-letter or three-digit region. Examples include `en-NG`, `ha`, `yo-Latn-NG`, `ig`, `ar`, `fr` and `es`. This bounded BCP 47 subset intentionally excludes variants, private-use tags and extensions.

```json
{
  "segments": [
    {"start_ms": 0, "end_ms": 1800, "speaker": "Amaka", "text": "The teams are out."},
    {"start_ms": 1800, "end_ms": 3200, "text": "Listen to the crowd."}
  ],
  "chapters": [
    {"start_ms": 0, "end_ms": 3200, "title": "Kick-off", "description": "Introductions"}
  ],
  "captions": true
}
```

- Use half-open integer millisecond spans with positive duration, in time order. Gaps are valid. Overlap within one list, a blank required field, unknown keys, invalid controls and a timestamp beyond the verified duration fail validation. Segments and chapters are ordered separately. Only declared plain text is accepted.
- Provide 1–5,000 segments and up to 300 chapters. The text and optional speaker label limits are 2,000 and 100 characters. Chapter title and description limits are 160 and 1,000 characters. The UTF-8 cue text and labels together are capped at 1 MiB. The maximum master duration is four hours. Derive continuous text from the ordered cues.
- A summary has exactly one field, for example `{"summary":"The opening exchanges."}`, with up to 10,000 characters. Captions require a true `captions` flag and a separate positive publication decision on the containing revision. No inference of human approval or automatic publication is permitted.


## Request a specialist result

Use [DJ-10 operations and recovery](../dj-10/OPERATIONS.md) for attempt status, deadlines, cancellation, retry, authorization and provider outages. The following profiles add a private DJ-09 JSON document with the `transcript` role. The only admitted worker input is a platform-owned audio master. Studio publishers can still review and publish human work for their own authorized media.

| Track | Existing v1 operation | v1 output kind | Required parent |
|---|---|---|---|
| `transcript` | `SPEECH_TRANSCRIBE` | `TRANSCRIPT` | None |
| `translation` | `AI_TRANSLATE` | `TRANSCRIPT` | Published canonical transcript |
| `summary` | `AI_SUMMARISE` | `DOCUMENT` | Published canonical transcript |

1. Call `jobs.submit` with a live platform editor, exact episode target, source version, expected edition version, track, language (`tag`), canonical UUID where required and a nonzero retry UUID. Reuse a key only for the identical request. A server-owned local `authorize(source, track, tag)` must return a `Policy` pinning provider, model, prompt version, permitted build UUID and maximum cost in micro-units. There is no default policy. The three labels are identifiers, never prompts or secrets. Reject missing consent or a disallowed destination at this boundary. Do no network I/O here.
2. The context and DJ-10 job commit together. A generic plan cannot commit a text job without the matching DJ-16 admission. For `optional=True` the text step follows required audio normalization. Both steps use the original master. If normalization succeeds and the optional step fails the workflow is `PARTIAL`. The master remains ready and no transcript appears.
3. Process the authenticated result through the existing DJ-05 inbox and DJ-10 receiver. A successful attempt records a registered private destination. A processor status report, a URL or an unsolicited JSON payload cannot establish success. Obtain the verified destination bytes privately **outside** the write transaction. Limit the read to 1 MiB and reject excess bytes.
4. Call `jobs.apply` using the original actor under fresh authority, exact target, request and attempt UUIDs, the original bytes and the server policy callback. Application verifies the build, charge ceiling, destination, registration size and SHA-256 digest, current permissions, source and edition. An identical replay of an active result returns its existing revision. A conflicting intervening edit wins against a late result. Re-read and submit a fresh request if the editor still wants the work. Never publish on delivery.

### Private artifact

The local `timed-text.v1` reader accepts one UTF-8 `application/json` object. The example uses synthetic identifiers. Supply every key once, without extra fields. Use the matching track's content shape above. The parent is null only for a transcript. The charge is an integer between zero and the approved ceiling. The build UUID is checked on the accepted DJ-10 attempt.

```json
{
  "schema": "timed-text.v1",
  "source": "cc95dc72-06f2-48d5-abcd-276f8436e522",
  "job": "845885a2-0b03-40e3-bb8f-c28cfcee6bef",
  "language": "en-NG",
  "track": "transcript",
  "canonical": null,
  "provider": "speech",
  "model": "model-2",
  "prompt": "prompt-1",
  "cost_micros": 80,
  "content": {
    "segments": [{"start_ms": 0, "end_ms": 1800, "text": "The teams are out."}],
    "captions": true
  }
}
```

This is a Django acceptance profile for private bytes. DJ-04 messages, DJ-05 event names and ordering are unchanged. The existing dispatch carries a media reference. It does not communicate a target language, canonical transcript or the local policy. Before activation, the worker and Django owners must agree and qualify a secure context handoff, private input and output reads, pinned builds, provider consent, actual spending limits, deletion and failure recovery. Any contract extension needs explicit owner and human review. No direct database access by a worker. Organization dispatch and direct video inference are outside the approved DJ-10 profile.

## Listener profile

The [isolated URL configuration](../../src/api/v1/transcripts.py) uses the DJ-14 server-bound `playback_principal`. Even on an episode available for public streaming, the verified Listener needs the current `listener.view_transcript` scope and DJ-12 `Action.TRANSCRIPT` access for that resource on every request. A stream grant alone is insufficient. Entitlement revocation, a withdrawn master or output, an unreleased episode, an obsolete tenant generation or loss of a published parent hides the text.

All paths below are GET requests relative to `/api/v1/episodes/{episode}/text/`. Use `transcript` or `translation` for `{track}` and the exact language tag for `{tag}`.

| Path | Response |
|---|---|
| `{track}/{tag}/segments/` | Ordered cues, speaker, position and times. Optional `q` searches cue text case-insensitively, up to 80 characters. |
| `{track}/{tag}/chapters/` | Ordered titles, descriptions, positions and times. |
| `{track}/{tag}/captions.vtt/` | UTF-8 WebVTT with escaped voice labels and text, when approved. |
| `{track}/{tag}/captions.srt/` | UTF-8 SubRip with speaker prefixes, when approved. |
| `summary/{tag}/` | Approved summary and its canonical revision. |

Pages include the text revision, parent, language, track, duration, caption availability and `next_cursor`. Use `page_size` from 1 to 100 (default 25). Repeat the same search with the returned `cursor` until it is null. The signed cursor expires after 900 seconds and binds the viewer, collection, query and revision. Restart from page one on 409 after a change. Malformed inputs or invalid cursors return 400. A missing authenticated binding returns 401. Unavailable or unauthorized content returns 404. Preserve `Cache-Control: private, no-store` on every response. Exclude bodies, search terms, cursor values, speaker names, provider information and credentials from logs and shared caches.

Use `start_ms` to seek. Highlight a cue when `start_ms <= position_ms < end_ms`, and clear the highlight in gaps. Render strings as text, preserve the selected language and direction, and give speakers and chapter controls accessible labels. Allow keyboard navigation, zoom, sufficient contrast and user control over auto-scroll and announcements. A client must test those behaviors with assistive technology. Server tests establish the data and export formats only.

## Invalidation and operations

- Editorial withdrawal immediately marks the published row and affected dependants stale. Editorial history remains private. On source replacement or withdrawal, selectors stop serving the old source without waiting for physical cleanup.
- Run [`retention.sweep(limit=10)`](../../src/domains/transcripts/retention.py) in a periodic maintenance loop. Choose a limit from 1 to 25. Each pass locks up to that many rows per category and skips rows in use. It erases obsolete local cue and chapter content, clears summaries, keeps non-content revision evidence and invalidates obsolete requests. A human edit can supersede a pending result without losing the edit. The returned pair counts revisions erased and requests invalidated.
- Continue periodic passes even if both counts are zero. Previously invalidated requests can acquire late outputs. The sweep queues ready obsolete destinations for DJ-09 removal. Use DJ-10 reconciliation for late, cancelled or withdrawn work and [DJ-09 maintenance](../dj-09/STORAGE.md) for grace periods, storage holds, retries and deletion receipts. A removal row alone cannot prove remote erasure.
- Before activation, wire the schedule and monitor reconciliation age, denied applications and pending removals without content in telemetry. Qualify end-to-end retention, export, provider deletion and restore under the approved data policy, including legal holds and backups. The Django sweep erases local text on obsolescence. External holds on bytes are enforced by DJ-09.
- To roll back, disable reads, submission and application, stop dispatch and reconcile or quarantine outstanding results with their owners. Preserve the database and private objects. Reverse the transcript migrations only on an empty disposable database. The guard refuses populated editions. Keep the media and job definitions while evidence uses their new choices. For populated deployments prefer a forward repair after backup and validation.
