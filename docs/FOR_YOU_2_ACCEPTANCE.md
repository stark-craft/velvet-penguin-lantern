# For You 2.0 — backend-only design and acceptance

No changes to the Sampark frontend, layout, controls, routes, feed response fields,
or recommendation taxonomy. Stage 4 changes only server-side recommendation
behavior. All existing eligible news remains accessible through pagination.

## Design
1. Derive bounded 30-day interest signals per signed viewer: explicit topics,
   outcomes, region and sources; current likes/dislikes and saved anchors;
   qualified dossier/source interactions; weak search taxonomy only with history on.
2. Use time decay, saturation and per-article/day/action caps; do not treat
   review/approval as personal taste. A current reaction replaces the old one.
   Current follows, not historical save counts, drive follow-up affinity.
   Current hidden stories supply bounded negative affinity; restore removes it.
3. Match foreground SQLite reading intervals only to currently eligible news,
   deduplicate overlap across surfaces, cap durations and merge with existing dwell rather than
   count both. A disabled/unavailable activity store is nonfatal.
4. Rank by editorial quality, freshness, coverage, explicit interests, learned
   topic/company/source affinity, region, follow-up similarity and negative feedback.
   Preserve deterministic editorial and diversity constraints. Direct dislikes
   reduce rank without deleting stories; hide remains the existing hard filter.
5. Optional local-only MiniLM reranking (top 96, at most 8 anchors, shared
   article-vector cache capped at 2048). No Samsung Chat/Web Search calls.
   If model files are unavailable, inference fails or the lane is busy, retain
   lexical ranking. No global Gatekeeper or scheduler changes.
6. Keep the existing cursor contract and cache only per-viewer snapshot ranking
   metadata for up to 16 snapshots. Recheck eligibility on every request. Changes
   to privacy/preferences invalidate persisted cursor snapshots. No persistent
   learned interest profile beyond existing recommendation/analytics data.
   Preference context hashes prevent reusing an obsolete cursor after a privacy change.
7. Pause prevents personalized ranking including saved boosts and semantic
   reranking. Events received while paused are marked ineligible for learning;
   after resume the timing reader excludes earlier intervals conservatively.
   Clearing search history removes stored search-intent events as well.

## Deployment
FOR_YOU_RANKING_V2_ENABLED=true (default; false restores V1 scoring/orchestration;
the safer word-boundary taxonomy and privacy handling remain in place).
FOR_YOU_SEMANTIC_AFFINITY_ENABLED=true (optional, existing flag; default false).
Local MiniLM must exist; no remote download. No migration, frontend rebuild,
or scheduler rerun needed. Restart backend only after scheduler is idle.

## Acceptance
From project root: python -m unittest discover -s tests -p "test_for_you_v2.py" -v
Then run the existing recommendation, activity store and analytics suites.
Compare two browser identities with different explicit preferences and votes;
verify neutral clears a prior vote; compare repeated opens with actual reading;
disable search history, pause, resume and reset; test hidden and removed content
during pagination; verify surprise_me off, zero exploration and old cursor recovery.
Verify source links, reaction counts, following and existing For You UI unchanged.
Benchmark cold and warm feed response on the corporate PC with and without local
MiniLM, under expected concurrency and while the scheduler runs. Check relevance
with a human-labeled set; no performance or relevance improvement is claimed
without measurement. Browser identity is not verified employee identity.

Limitations: company vocabulary is deliberately bounded; semantic reranking is
shortlist-only and opt-in. Reading signals from earlier corpus articles that can
no longer be matched are not imported from Analytics. Earlier validated dwell
events remain usable. Session metrics are estimates, not proof of reading.
