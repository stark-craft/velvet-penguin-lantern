# Intelligence Storage 2.0 — phase 7.1: shadow database

## Scope and safety

- Existing JSON storage remains authoritative. No reader, API response, UI,
  training, analytics, VOC, or recommendation identity is changed.
- The SQLite store is in the actual NEWS_RUNTIME_DIR/intelligence_store/intelligence.db.
- The current unified history directory is the only import source. Manual
  searches, private viewer briefings and internal authored contributions are excluded.
- Random UUID4 hex share_id is assigned once per exact article identity. The
  existing article_id, article_key, links and all article payload fields are
  preserved. Identity registry is separate from versioned article payloads.
  Different exact URL strings are not merged automatically. No title-only
  fuzzy matching. Stable IDs are DB-local; preserve the database in deployments.
- Each briefing preserves original order, duplicate occurrences and historical
  payload revisions. A repeat article can have updated summary/source coverage.
- Import is transactional per briefing. Malformed inputs are reported without
  destroying previous good data. Old payloads are pruned only when no retained
  briefing references them; hashes and IDs remain as non-content tombstones.
  Extended shared-content retention is NOT implemented yet.
- Shadow writes do not fail successful legacy publication. A shadow error is a
  cutover blocker. JSON is never deleted by this new module. Existing JSON
  retention remains as before.
- No external API or model inference during import. No share/deep-link route yet.

## Offline first import

Stop the backend when the scheduler and training are idle, preserve the complete
runtime backup, and use the same runtime path configured for your environment.
From repository root (active Python environment):

    python -m unittest discover -s tests -p "test_intelligence_store.py" -v
    python -m news_scrapper.intelligence_migrate import --runtime news_scrapper/runtime
    python -m news_scrapper.intelligence_migrate audit --runtime news_scrapper/runtime

Audit must return ok=true, mismatches=[], extra_db_files=[], integrity=ok,
foreign_key_errors=0. Compare active article count vs total occurrences: repeats
are expected. An empty archive is not a successful validation. The CLI never
deletes JSON or prunes data. Run offline for a consistent comparison.

## Enable dual write

Add to the local .env, only after backup and successful audit:

    INTELLIGENCE_SQLITE_SHADOW_ENABLED=true

Restart the backend when idle. Startup reconciliation imports the retained
unified history before the scheduler owner starts the worker. The next natural
scheduler publication mirrors the completed JSON and reconciles retained files.
Administrative briefing mutations using the shared writer are mirrored too.
Runtime reconciliation skips unchanged size/mtime pairs; the offline audit
still checks reconstructed content. Any unexplained file mismatch blocks cutover.

After the next natural cycle, stop when idle and rerun the audit. Inspect the
[INTELLIGENCE DB] logs and verify all existing screens. Do not force a scan
solely for migration. If a shadow error occurs, retain JSON and repair/reimport.
To disable, set flag false and restart. No existing JSON behavior depends on DB.

## Next gate

Migrate all read AND mutation paths together: latest/meta, For You candidate
pool, historical/archive search, Samsung retained feed, review/remove/restore,
legacy paths and runtime scheduling metadata. Validate exact behavior, access
control, latency, cache invalidation, and failure recovery before enabling
SQLite-authoritative reads and retiring permanent JSON. Search indexing and
shared links are deliberately deferred until the read cutover.
