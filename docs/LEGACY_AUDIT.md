# Preliminary repository audit and limitations

Remote inspection on 26 November 2026 found repository `Leydotpy/90-Nutmegs-db`, default `main`, branches `main`, `work`, `codex/approved-sf00-sf05`, `codex/approved-sf00-sf06`. The approved checkpoint was 2 commits ahead and 1 behind main in the GitHub comparison (190 changed files reported). The SF ledger records SF-00–06 approved, last approval 14 October 2026; SF-07, 10, 16, 17 ready. The new greenfield programme does not inherit those implementation approvals.

Sources (branch references must be pinned by DJ-00):
- [Approved ledger](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/SANFOOTBALL_IMPLEMENTATION_STATUS.md)
- [README](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/README.md)
- [Architecture baseline](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/architecture-current.md)
- [Content canonicalisation](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/content-canonicalization.md)
- [Runtime](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/runtime.md)
- [Master](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md)
- [Concern manifest](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/CONCERN_MANIFEST.md)
- [Source map](https://github.com/Leydotpy/90-Nutmegs-db/blob/codex/approved-sf00-sf06/docs/SOURCE_SECTION_MAP.md)

The historical SF-00 snapshot records 540 files, 478 Python files under app/, 67 Django registrations, 88 repository models, 49 numbered migrations, and 174 non-admin URL leaves. These are historical counts, not freshly measured. The original app includes media/audio/video/images/transcription, recommendations and custom framework routing; optional heavy-worker dependencies were separated but not architecturally independent. SF-01 review records defects in guest queue merge, follow/library operations, partial playback update and dashboard audio route; reproduce behavior against current refs and fix by fresh design, not by preserving defects. The historical architecture document flags an original master checksum mismatch; pin exact source and record discrepancy, do not silently overwrite it. SF-06 documented publication and category/plan separation; preserve these requirements, not its models.

Remote inspection read the manifest, source map, opening master sections, historical architecture/runtime excerpts and ledger. It was not a full line-by-line source audit, local Git clone, test execution, production inspection or verification of unpublished Codex changes. DJ-00 owns these tasks; new requirements must be traced against the full original master before code begins. No remote branch has been created by this pack.

## v1.1 identity decision
The original SF-05 approval and Clerk-based master are historical. User selected native Django Auth + django-allauth on 26 November 2026; actual account export, installed package capabilities and legacy data volume remain unverified. DJ-00 and DJ-06H must collect evidence without modifying legacy or live data.
