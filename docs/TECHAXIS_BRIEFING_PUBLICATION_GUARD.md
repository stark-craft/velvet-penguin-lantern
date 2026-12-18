# Scheduler briefing publication guard — 18 December 2026

## Problem and resulting behavior

Some scheduled crawls finish with only one or two news stories. Previously any
nonempty final result became the latest intelligence.db edition and could be
replicated to Linux, requiring manual removal. New scheduler editions must now
pass BOTH checks before publication:

- At least 20 distinct article identities, using the existing canonical URL /
  article ID / fallback identity rules. Repeated identical stories do not count
  toward the minimum.
- At least 102400 bytes (100 KiB) of JSON. One large article cannot pass the
  independent distinct-story minimum.

Thresholds are configurable in the Worker backend .env:

```dotenv
BRIEFING_PUBLISH_MIN_ARTICLES=20
BRIEFING_PUBLISH_MIN_BYTES=102400
```

These are also the defaults when keys are absent. Positive integers are required;
invalid configuration fails publication rather than silently disabling the guard.
This is a completeness check, not a guarantee that article content is accurate.
It intentionally favors retaining the previous edition over publishing a small
but otherwise legitimate edition. Review thresholds if normal output changes.

## Implementation

`news_scrapper/application.py` validates the final enriched results before learner
archive logging and before either JSON-history or authoritative SQLite publication.
An empty result now fails this gate too. A rejected valid JSON result is written
under `INTELLIGENCE_STORE_DIR/rejected/<random>/briefing_<timestamp>.json`, outside
published history and pending directories. It logs `PUBLICATION REJECTED`, returns
False, and uses the scheduler's existing failure retry delay (normally 600 seconds).
No success message is emitted for a rejected edition. Diagnostic JSON is not
automatically published on a later run. Diagnostic storage currently has no
automatic retention cleanup.

`news_scrapper/intelligence_store.py` independently enforces the same policy in
`publish_file`, on the parsed staging file and actual byte size, before writing
briefings, article versions, membership, or pruning. Existing pending files remain
available if this second check rejects them. A rejected scheduler run leaves the
previous latest edition, existing membership, and retention unchanged.

Historical offline `import_file`/migration, audit/export, replication, and explicit
administrative `replace_briefing` are intentionally unchanged. This policy protects
new scheduler publications; it does not retroactively remove small historical
editions or filter arbitrary externally imported DB snapshots. The current Worker
is authoritative, so it uses guarded `publish_file` for every scheduled edition.
Existing sync may still replicate the previous good database; the rejected edition
itself never enters that database. No changes to sync_config.json or Linux are
required for this Worker publication fix.

## Rollout from local Windows source

Not deployed by the chat. Get these two updated files from Phoenix into local
`C:\scrappyV3`, then copy to the corresponding locations under
`C:\TechAXis_Worker\backend`, keeping a dated backup of each existing destination:

1. `news_scrapper/application.py`
2. `news_scrapper/intelligence_store.py`

Stop the Worker scheduler process cleanly while idle before replacing the pair;
restart using the existing Worker launcher afterward. A running Python process
does not pick up this patch merely because files were copied. Do not stop/restart
the separate intelligence sync task for this source change. Do not deploy these
files to Linux or Sampark just for this fix. No UI files, databases, migrations,
credentials, or Hunt state need replacing. Existing .env need not change because
the default thresholds are active automatically.

Rollback: stop the Worker cleanly, restore BOTH backed-up Python files, and restart
its existing launcher. Database state is not restored or modified for code rollback.
Removing these .env keys does not disable the default guard.

## Verification

25 focused Python unittest tests passed locally: 9 publication policy tests,
7 store tests, and 9 cutover/lifecycle tests. Coverage includes one/two padded
stories, duplicated payloads, too-small JSON, empty results, threshold boundaries,
invalid configuration, healthy publication with retention, and unaffected admin
edits. Application source syntax checked separately; no live crawl, model/API call,
or Windows/Linux deployment was performed. Production next-run behavior remains
to be observed after Worker restart.
