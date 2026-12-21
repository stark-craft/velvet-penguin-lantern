# Shareable Hunt capacity report — 21 December 2026

User requested a nontechnical team-chat ping and current optimized Linux result table. Published docs/TECHAXIS_DISCOVERY_HUNT_CAPACITY_REPORT_2026-12-21.md with only current run data, 850 error-free players, peak 275.07 RPS at 600, 900 first timeout stage (888/900), aggregate 8538/8550 completes, 136788/136800 HTTP 200; explicit 850 P95 8.91s and no 1000+ claim. Production rollout not yet performed. For deployment only news_scrapper/discovery_hunt/service.py needs update, then restart existing FastAPI backend preserving the launch settings, .env, activation dates and databases. The tested candidate remains in ~/hunt_stress_test/candidate_service.py (SHA256 printed in report). SQLite embedded, no DB service restart/reset. WAL activated lazily by the new store on first access. User wants maintain local DEV parity. Rollback restores original service.py and restarts backend, preserves latest DB progress (unchanged schema; journal mode WAL compatible with old code). No need to deploy load runner or UI to production.

---

# Optimized Hunt Linux capacity result — 21 December 2026 (candidate not deployed)

Same isolated ramp: old failed first at 250; optimized candidate all 850 complete, first 12 transport timeouts at 900 (888/900 complete). 4.25x highest observed error-free users (200 -> 850), 3.6x first failure stage. 136800 requests, 136788 HTTP 200, 12 timeouts; all prior levels complete. Peak measured 275.07 RPS at 600. At 250 p99 2249.4 -> 1236.7ms, max 5315.4 -> 1304, 250/250 completed. Latency-passing highest remains 100; 50 candidate missed endpoint offer SLA, 150 candidate aggregate slower than baseline. At 900 p95 10.5s, leaderboard endpoint p95 14.8s, client timeout 15s; no crash. Current rank query scans all completed records and test DB grows across stages (8650 prior/seeded completions before 900); possible next optimization indexed top10/personal rank, confirm separately. Report ~/techaxis-hunt-loadtests/run-20261221-161236-076c68/report.json and report.csv. Full table docs/TECHAXIS_HUNT_LOAD_TEST.md. No live code/DB changes, no production deployment yet.

---

# Hunt database contention candidate — 21 December 2026 (not deployed)

User confirmed isolated failure log `Discovery hunt progress write failed: OperationalError` after the 250-player first failure. Exact SQLite error omitted; lock contention strongly suspected. Candidate service.py caches store per path, initializes schema once, enables WAL with FULL durability, uses query-only deferred reads for state/leaderboard and serialized writes before BEGIN IMMEDIATE; logs safe busy/locked classification. Existing schema, progress, mission and auth unchanged. New runner --hunt-service path loads pinned candidate only inside isolated subprocess, records variant and hash. Copy new runner and service.py as candidate_service.py to ~/hunt_stress_test, test with --hunt-service candidate path and same 50 increments to 1000, 2s think, 1000 seed, stop-on error. No live deployment yet. 19 tests passed; local A/B at 400 (0.3s think) old 728.56 RPS p95 531.9 p99 1138; candidate 999.27 RPS p95 363 p99 382.8, both complete. Do not extrapolate local to Linux production. See docs/TECHAXIS_HUNT_LOAD_TEST.md.

---

# Linux Hunt first operational failure measured — 21 December 2026

Error-mode ramp 50,100,150,200,250 with 2s think, 1000 seed: first flow failure at 250 (249/250 complete, one Progress mismatch at step 3) despite all 3995 HTTP responses being 200. Across all stages 749/750 completes, 11995 HTTP 200. Largest error-free stage 200; largest latency pass 100; 150 already misses endpoint p95. At 200 RPS 187.53/p95 906.4 ms; at 250 RPS 205.35/p95 1170.3/p99 2249.4/max 5315.4 ms. Likely SQLite contention and swallowed hook error (not confirmed). Target isolated log ~/techaxis-hunt-loadtests/run-20261221-155329-2a82e5/server.log; grep progress write failed/OperationalError/database is locked. Detailed table and next optimization proposal in docs/TECHAXIS_HUNT_LOAD_TEST.md. No crash observed, no production changes. Test covers Hunt API/storage only.

---

# Discovery Hunt error-limit ramp — 21 December 2026 (runner updated; Linux test pending)

User wants first failing concurrency in 50-player increments, regardless of latency. Added --stop-on error, separates latency pass from error-free completion, records successful throughput, p50/p95/p99/max and endpoints, saves report.json and report.csv each round. Default mode unchanged. Test runner raises its own fd soft limit within hard cap when needed; no production changes. Run --levels "$(seq -s, 50 50 1000)" --stop-on error --think-seconds 2 --seed-completed 1000 from uploaded updated script. First operational failure under synthetic workload, not necessarily crash; 1000 is bounded cap. Shared host resources require low traffic. Local smoke passed, target run pending. See docs/TECHAXIS_HUNT_LOAD_TEST.md.

---

# Discovery Hunt measured Linux baseline — 21 December 2026

User supplied actual isolated load-test output after the Python compatibility fix. 25/50/100/200 all completed with zero errors (6000 HTTP 200 total). 100 largest passing stage: p95 47.5 ms, p99 1088.9 ms. 200 completed 200/200 at 208.78 requests/s but p95 630.1 ms, above 500 ms target; p99 1239.9 ms, max 2544.6 ms. Ramp stopped; 400 untested. Test on same Linux host but separate process/DB, synthetic hooks and share lookup, not full Sampark. Report ~/techaxis-hunt-loadtests/run-20261221-154518-10baed/report.json. SQLite BEGIN IMMEDIATE on reads is a plausible bottleneck, not proven. Suggested repeated stages 100,125,150,175,200, --rounds 3. No production modifications. Detailed evidence in docs/TECHAXIS_HUNT_LOAD_TEST.md.

---

# Discovery Hunt capacity test — 21 December 2026 (runner ready, Linux execution pending)

User requested real-time simultaneous quiz capacity. Added scripts/stress_test_discovery_hunt.py and docs/TECHAXIS_HUNT_LOAD_TEST.md. Separate single-worker loopback HTTP server uses deployed Hunt router/store, identity verification and rate limiter; synthetic preference/feed/follow action hooks and share lookup; fresh test DB, 1000 synthetic completed rows, no production .env/DB/port changes. Default ramp 25,50,100,200,400, 2-second jittered think time, progress/state/leaderboard checks, stop at failed stage (100% completed/HTTP 200, p95 total and per route <=500ms, p99 <=2000ms). --rounds 3 repeats each level. Local smoke 50/50 complete, 800 successful requests at 0.3s think time; this does not establish target capacity. Upload script from local PC and run using Linux venv; see guide. Full Sampark performance requires isolated end-to-end staging beyond this Hunt-only test. No production feature code changes. Linux capacity result pending.

---

# Source timeout handling — 18 December 2026 (code ready, deployment pending)

User confirmed scheduler Worker START_SCHEDULER.bat now starts after the Hunt-import fix. New observed issue: MediaNama and Storyboard18 robots/feed network timeouts. Samsung US Newsroom website fallback supplied 23 candidates and is working. Added per-crawl SourceAvailabilityMiddleware: robots fetch one 8-second attempt; unavailable robots yields internal deny-all rules; unreachable host skipped for this crawl; discovery requests one retry; guessed feed probes no retries; article defaults unchanged. Other hosts continue and next crawl retries the failed hosts. No remote-network repair claimed. Copy only crawler/news_aggregator/middlewares.py and settings.py under news_scrapper from local source to Worker backend with backups, preferably between crawler subprocesses. Next Scrapy subprocess loads changes; no Linux/UI/.env/database change or scheduler restart needed solely for this patch. 12 focused tests passed with actual Scrapy 2.20.0 robots middleware. See docs/TECHAXIS_CRAWLER_SOURCE_TIMEOUTS.md for behavior, limits and rollback. Live Worker validation pending.

---

# Worker startup hotfix — 18 December 2026 (deployment pending)

After copying the publication-guard files, START_SCHEDULER.bat preflight passed but application import failed: ModuleNotFoundError news_scrapper.discovery_hunt. Worker corpus reported 173 briefings / 22926 occurrences / latest briefing_2026-12-18_11-20-19.json. Root cause: application.py had acquired an unconditional Hunt hook import from the portal feature; the headless Worker does not ship that package. Fixed application.py by resolving the deployment role after dotenv and require_worker_entry, using a no-op hook only for scheduler_worker, and importing the real Hunt service for web roles. No package, DB, .env, launcher, or Linux changes required. 4 focused import-isolation tests passed; next Worker restart result pending. The existing publication gate remains intact. A direct local PowerShell source hotfix with backup was provided so the user need not fetch GitHub on Traxon.

---

# Latest checkpoint — 18 December 2026: scheduler publication guard (code ready, not deployed)

New scheduler editions require BOTH >=20 distinct stories and >=102400 JSON bytes. Tiny, empty, or duplicate-filled results are rejected before archive/publication; previous intelligence.db edition remains live; diagnostic JSON goes to intelligence_store/rejected and existing failed-run retry applies. Independent publish_file gate prevents direct scheduled staging bypass. Historical migration and admin edits remain unchanged. Copy ONLY news_scrapper/application.py and news_scrapper/intelligence_store.py from Phoenix to the idle/stopped TechAXis Worker backend with dated backups, then restart its existing launcher. No Linux, Sampark UI, sync config, DB reset, or Hunt changes needed. Optional Worker .env keys: BRIEFING_PUBLISH_MIN_ARTICLES=20 and BRIEFING_PUBLISH_MIN_BYTES=102400; defaults apply without edits. See docs/TECHAXIS_BRIEFING_PUBLICATION_GUARD.md. 25 focused tests passed plus Python syntax checks; live rollout pending.

Production Hunt operational note: user confirmed leaderboard patch/restart and Hunt DB reset with backup hunt_leaderboard_before_1797587075963605047. A later reset attempt stopped the backend then failed because Linux helper functions had different names; that attempt did not reach database movement. A self-contained recovery/reset command using saved launch.json was issued; execution result has NOT been provided. Do not claim the later recovery succeeded without the user's output; prioritize recovery if still down. Do not reset any other database.

---

# Samsung TechAXis — current conversation context / resume here

## Latest staged update — Settings leaderboard, Knox labels and SQ06

Owner requested a Settings View leaderboard button, clearer leaderboard/completion presentation, verified Knox IDs instead of Explorer/directory names, and making SQ06's whole-image click open the leaderboard.

Root cause confirmed: participants already stores normalized verified knox_id; leaderboard router was replacing it using optional EMPLOYEE_DIRECTORY.search and falling back to Explorer rank. Removed that lookup. API now emits knox_id and compatibility name=knox_id directly from stored rows. Identity still comes from resolve_knox_id on the authenticated Sampark gateway request, never from a user-supplied display-name/Knox JSON field. Existing and future participants use the same stored IDs. No DB migration, reset, extra name column, demo seeding or launch-window change needed. Existing start/end timestamps produce duration_ms; progress/status metadata remains necessary.

During the active Hunt window, any authenticated employee can now READ the board, including before finishing/skipped participants. Only completed participants appear in ranks. Top10 plus current ranked employee outside top10 remains. No row for an unranked viewer; UI explains how to join. This is the intentional access expansion for the requested Settings entry. Untrusted/unauthenticated requests remain denied. After expiry Settings hides the entry and the dedicated board view expires using server timing.

Frontend: new shared HuntLeaderboard.jsx used by /discovery-leaderboard route in SamparkApp and SQ06 completion modal. Settings shows View leaderboard while authenticated Hunt availability is true, using a read-only state call (never claims/reoffers an invitation). Existing settings close/cancel behavior retained. SQ06 click and its button both open the shared leaderboard; back returns to completion, Return to TechAXis remains separately available. Completion time/rank now use larger two-column cards and show resolved Knox ID. Shared board has navy header, light readable table, rank/time summary, top3 rank accents, green YOU row, loading/empty/error/expiry/refresh/back states. No new UI package or route outside the existing SPA.

Runtime files for THIS incremental update:
- news_scrapper/discovery_hunt/service.py
- news_scrapper/discovery_hunt/router.py
- news-ui/src/sampark/SamparkApp.jsx
- news-ui/src/sampark/SamparkSettingsModal.jsx
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx
- news-ui/src/sampark/discovery-hunt/HuntLeaderboard.jsx (NEW)
- news-ui/src/sampark/discovery-hunt/discovery-hunt.css

Deploy backend pair before new UI; compatibility name already contains Knox ID for the prior UI. Rebuild/integrate the five frontend files through Sampark team. Preserve current .env, production participation DB and fixed Dec18 14:31:15 IST start/Dec25 expiry. Do NOT rerun the previous six-file installer for this small patch: it forces Hunt disabled and could revert new files. No Traxon/sync/media/artwork changes. No deployment of this patch has been performed by assistant.

Verification: 16 focused backend tests passed, including verified-ID labels, authenticated unranked read, rejected untrusted peer, and ignoring a browser-supplied impersonation identity on Start. Temporary real React renderer checked top10+rank15, Knox ID/own row highlighting, unranked state, expiry, navigation back, SQ06 click opening the shared board and returning to completion. All edited JSX/CSS parses. Full portal/Vite build, Settings browser interaction and actual Sampark deployment remain pending.


## Hunt activation confirmed — 18 December 2026, 14:31:15 IST

Actual owner output: backend PID 3404134; HUNT ACTIVATED — backend listening.
Starts 2026-12-18T14:31:15+05:30; ends 2026-12-25T14:31:15+05:30.
Log /data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493/backend_activation_20261218_143115_210481.log.
Activation .env backup /data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493/env_before_activation_20261218_143115_210481.
Original pre-deployment source/.env rollback baseline remains hunt_before_deploy_20261218_132400_937493. Hunt enabled, DEV replay false. No employee DB reset or demo production entries authorized.

This supersedes earlier pending/disabled statements. Backend installation and activation/listener are confirmed by owner output; actual SQ00 display, mission completion, real production leaderboard and Sampark frontend asset/gateway acceptance are not yet observed. Owner says UI merge done; exact deployed bundle/artwork loading remains conditional until browser result. Next simply refresh Sampark as a first eligible production Knox employee. If missing, inspect the EXISTING discovery-hunt/open request/response in DevTools Network after reload: no request suggests frontend mount/bundle/identity loading; 404 route/gateway; 401/403 identity forwarding; available=false window/config; show_intro=false can mean invitation previously claimed, skipped/quit/completed, or playing tracker resume. Do not manually POST /open for diagnosis: it claims the one-time invitation. Never clear all participant state to troubleshoot one user's popup. Do not regenerate the fixed start timestamp or rerun the installer (it disables Hunt) for routine restarts.


## Confirmed Linux backend installation — 18 December 2026, 14:00 IST

Owner supplied successful terminal output:
- Backend PID 3187677.
- Log: /data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493/backend_install_20261218_140037.log.
- HUNT BACKEND INSTALLED — backend listening; Hunt disabled pending activation.
- Rollback baseline: /data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493.

This confirms the local six-file package installation command completed and its new process/listener check passed. It does not independently prove the entire portal flow, latest frontend deployment or active Hunt. Installer set DISCOVERY_HUNT_ENABLED=false and DISCOVERY_HUNT_DEV_REPLAY=false, preserving other .env settings and employee/Hunt database state. No Traxon or intelligence-sync change.

Next: establish whether Sampark team deployed the updated frontend with all seven SQ00–SQ06 images. Only then issue the production activation command with one explicit real launch timestamp and seven-day window. No exact launch timestamp chosen yet; do not reset it on later restarts. No additional standalone validation requested. Existing local rollback helper: /data/AUTO/s.vineet/techaxis/venv/bin/python -B ~/deploy_hunt_backend_local.py --rollback. Baseline contains private .env and launch_environment.json; never paste/upload their contents.


Updated: 18 December 2026, IST. Owner: Vineet Singh.
Repository: stark-craft/velvet-penguin-lantern.
Working branch: test/phoenix-workstation-truth-20261112 (Phoenix).
Latest application/feature commit at this checkpoint: f80cc002bff01e44af9a183926c68a7203bdb449.

## Latest deployment decision — 18 December, Linux backup first

Owner now authorizes preparing the first production Hunt backend rollout, superseding the earlier deployment hold **only for this requested rollout**. Sampark UI files have been shared; actual frontend deployment is unconfirmed. First take the scoped Linux baseline backup; no replacement/restart yet. Read [TECHAXIS_HUNT_LINUX_DEPLOYMENT_ROLLBACK.md](TECHAXIS_HUNT_LINUX_DEPLOYMENT_ROLLBACK.md) for candidate six files, backup command, state preservation and recovery sequence. Owner now supplied BACKUP READY: `/data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493`; backend still running and files/settings unchanged. Package upload, source replacement and restart remain pending. Use that baseline for rollback. Latest candidate is 54bcac36, including owner's 18px inset / 21px overlap / #040c2e panel settings. Preserve Traxon and sync.

## Historical resume instruction and stopping point (superseded above)

Read this document FIRST, then TECHAXIS_DISCOVERY_HUNT.md and TECHAXIS_LINUX_CONTENT_LAUNCH_HANDOFF_2026-12-17.md for detail. TECHAXIS_MIGRATION_PROGRESS.md contains the long historical execution log. Its older instructions are not automatically the next step.

Owner asked to save all context before giving the next task. That next task has NOT been provided. Do not initiate another deployment, database deletion, scheduler change, or feature revision merely from historical pending instructions. Work only on Phoenix unless owner redirects.

Owner prefers quick execution and concise, directly runnable instructions; do not repeat extensive standalone validations or ask for already known architecture. Retain the essential transaction/target/rollback correctness needed for a change. Never call an issued command completed without actual output or distinguishable owner confirmation.

## Deployment boundary — critical

Discovery Hunt remains committed/staged for DEV. The owner explicitly postponed Linux/Sampark deployment; no later authorization to deploy Hunt was received. Do not build and ship the entire current Phoenix frontend to production while applying a separate small fix.

PDF-download behavior is a separate targeted two-file frontend patch for the Sampark team; committed but no deployment confirmation.

Windows authoring contribution snapshot was uploaded to Linux; installation/image-repair outcomes remain partly unconfirmed. The original guarded installer aborted before live mutation. See the incident record below instead of asserting a clean installation.

Latest briefing removal + forward sync was requested and a one-shot command issued. Owner moved on with “Great now for the quiz”; exact deleted edition and successful sync output were not pasted. Do not repeat deletion: it would remove a different/latest remaining edition.

## Host and runtime map

- DEV source: C:\scrappyV3. Backend main.py at this root. Virtualenv C:\scrappyV3\venv; frontend C:\scrappyV3\news-ui. Uvicorn main:app. Vite dev optional; npm run build produces news-ui/dist.
- Traxon old portable: C:\App_Portable, backend subfolder and python_embed. Old scheduler was stopped for cutover and retained for rollback. Do not start its scheduler alongside the headless worker.
- Active worker: C:\TechAXis_Worker; backend under backend; embedded Python python_embed/python.exe. Sole production intelligence generation owner after December 16 cutover, confirmed December 17 genuine completed cycle. Headless, no portal HTTP listener.
- Worker intelligence DB: C:\TechAXis_Worker\backend\news_scrapper\runtime\intelligence_store\intelligence.db.
- Existing forward publication/sync: C:\TechAXis_Worker\sync, run_sync.py, sync_config.json. source_database already points to worker DB. Task TechAXis-Intelligence-Sync, five-minute schedule; preserve generation manifests, SSH trust and receiver state.
- Linux last documented release: /data/AUTO/s.vineet/techaxis/releases/production, backend subfolder; venv /data/AUTO/s.vineet/techaxis/venv. Shared runtime last documented under release/runtime/news_scrapper, but use the installed NEWSSCRAPPER_RUNTIME_DIR rather than assume backend-local runtime.
- Linux API last documented 107.108.92.189:18080, one Uvicorn worker, application_server role, sampark_sso identity, scheduler and Samsung pipeline false. Current live PID/launch is not freshly inspected.
- Sampark serves frontend and authenticated gateway. Preserve existing trusted-gateway policy, proxy/header handling, employee identity, admin choices and .env secrets. No DEV identity settings on Linux.
- Linux owns employee analytics, preferences, reactions, saved stories, notifications, workflow, VOC, hunt participants and private stores. Intelligence replication does not copy those stores.
- Internal contribution JSON/covers/originals are separate business content, not transported automatically by intelligence DB sync.
- Reverse feedback/training and remote Report/Jira execution have separately recorded gates; no activation was authorized by these latest tasks.

## Discovery Hunt — current functional contract

Five sequential missions, no campaign ID and no numerical score:
1. Save preferences and build the personalized For You feed.
2. Visit the active Research route.
3. ONE new successful Like OR ONE new successful Follow during this mission.
4. Launch the existing valid Knox sharing action for a story. Launch does not prove message delivery.
5. Visit active Samsung News > SRI-D internal.

Server owns progress, participant state, revisions, start/end timestamps and ordering. Preference/feed/Like/Follow hooks run after authenticated product writes succeed. Direct client story_liked/story_followed hunt actions are rejected. Dislike, reaction clear, duplicate unchanged Like and failed requests do not complete mission 3.

One participant per verified Knox identity. Welcome claimed once across devices/tabs. Skip, Quit and completed states suppress future ordinary invitations; playing can resume from compact tracker. Closing the browser does not reliably end timing: the timer continues until completion or explicit Quit. Start timestamp cannot be reset by repeat starts.

Production window: DISCOVERY_HUNT_ENABLED plus explicit timezone-aware DISCOVERY_HUNT_START_AT, exactly seven days. No launch date has been approved here. Example dates in older docs are illustrative. Missing/invalid config fails closed.

Hunt DBs are separate from intelligence.db: NEWS_RUNTIME_DIR/discovery_hunt/discovery_hunt.db and discovery_hunt_dev.db. DEV replay requires development + knox_development + DISCOVERY_HUNT_DEV_REPLAY=true. Test identity setting already discussed: TECHAXIS_DEV_KNOX_ID=discovery.test. DEV enabled/replay settings belong only on DEV.

Original hunt integration: a66825ec2b1bdcd20d320a3652f28ea9abb8aa37.
Artwork integration: 5df13435480eb48664f6af96f79b6b970fea903e.
Mission auto-reopen/simplified presentation: b57bcff96226241c9dd3b7eb1c20bd0786f4af36.
One Like/Follow, two-second transitions and borderless art: 9b2ff71104744c65af4681789deb690d76aa1372.
LATEST seven-image welcome/one-second/leaderboard revision: f80cc002bff01e44af9a183926c68a7203bdb449.

## Latest hunt presentation at f80cc002

Owner has seven revised internal design-team PNGs:
- SQ00: invitation/welcome, replacing the coded introductory design.
- SQ01–SQ05: missions one through five.
- SQ06: completion.
These files have not been uploaded to ChatGPT or GitHub. Questions are still the same five, with the previously approved one Like/Follow mission-3 change. The images can contain embedded labels and Start buttons.

Whole SQ00 image is a native clickable button calling the existing Start command. Skip quiz sits directly underneath and follows the existing permanent Skip behavior. The initial welcome is immediate after the authenticated offer response, with no artificial delay. Network/identity resolution still happens first.

First mission, later mission and completion automatic transitions now wait ONE second (1000ms), replacing 2000ms. Manual tracker reopening remains immediate. Same-mission polls do not reopen a minimized clue or restart a pending timeout. Expiry, unavailable/terminal state, newer transitions and manual minimize/open prevent obsolete delayed popups.

Clicking a mission artwork anywhere, including the embedded Start Mission label, minimizes it without awarding progress or changing server timing. Compact tracker shows current clue name/time and reopens the large image.

Artwork and footer use the same 100% width with no margins/gap. Image keeps its proportions, with automatic height and scrolling for short viewports; footer shares the image edge, rounded outer assembly and thin border. Native/embedded PNG corner appearance must still be checked on DEV. No assumed pixel hitboxes. Warm amber Skip/Quit buttons; quit confirmation centered in the same bar, contrasting pink End hunt and mint Keep playing. Error/retry states remain conditional.

Completion keeps SQ06 and elapsed time/current rank. No numerical score. View top explorers opens a separate styled leaderboard view with a personal rank panel and highlighted YOU row. Back to completion and Return to TechAXis retained.

Leaderboard SQL now ranks all completed participants deterministically using duration, end time and Knox ID as final tie-break. It returns top 10 plus current employee when outside top 10, at their actual rank, without duplication. Thus a user outside top 10 sees 11 rows; a top-10 user sees at most 10. Existing completed-only/window authorization remains. API exposes display name or anonymous Explorer label, not raw employee IDs. Preview-only synthetic names clearly show Demo Explorer.

Current runtime copy set for this revision:
- news-ui/src/sampark/discovery-hunt/DiscoveryHunt.jsx
- news-ui/src/sampark/discovery-hunt/discovery-hunt.css
- news-ui/src/sampark/discovery-hunt/useDiscoveryHunt.js
- news_scrapper/discovery_hunt/service.py
- news_scrapper/discovery_hunt/router.py

Supporting files:
- scripts/copy_discovery_hunt_artwork.ps1
- scripts/seed_discovery_hunt_dev.py
- .gitignore
- docs/TECHAXIS_DISCOVERY_HUNT.md

DEV Uvicorn restart required after the Python changes; npm run build in news-ui for the FastAPI-served frontend, or use the local Vite development server. Do not silently replace production frontend with the DEV build.

## Revised image script / demo entries

Place the seven revised PNGs initially in:
C:\scrappyV3\assets\discovery-hunt-revised

From C:\scrappyV3:
powershell -ExecutionPolicy Bypass -File .\scripts\copy_discovery_hunt_artwork.ps1

The script copies to news-ui/src/sampark/discovery-hunt/artwork and canonicalizes to SQ00.png–SQ06.png. Supports extra spaces/leading zeros such as SQ 02.png or SQ002.png; expects exactly one matching PNG per screen and does not guess ambiguous duplicate mappings. Default source/root may be overridden with -Source/-Root. Only PNG input is supported in this version. Replaces all seven old local images. Source folder and Vite artwork folder are ignored by Git; never force-add the assets. Vite optionally bundles them into hashed normal static assets; missing images fall back to text.

For nine fake leaderboard finishers, after opening DEV hunt once to initialize its separate DB:
.\venv\Scripts\python.exe .\scripts\seed_discovery_hunt_dev.py

To remove them:
.\venv\Scripts\python.exe .\scripts\seed_discovery_hunt_dev.py --remove

Seeder only opens discovery_hunt_dev.db with existing DEV Knox replay configuration. Adds discovery.demo.01–09 with synthetic completed times; re-running refreshes only those nine demo identities. Real test employee progress remains unchanged. No production DB insertion. Nine demos + one real completed tester yield ten entries; test an outside-top-10 case with more finishers if specifically requested later, not by expanding production fixtures.

Verification at f80cc002: 14 focused backend hunt tests passed, Python compilation/controller syntax/JSX parsing passed, SQL fixtures confirmed top 10 plus a user ranked 15 produces 11 rows and a top-10 user produces 10. Full Vite build, real seven-image appearance, actual browser behavior, demo script execution and host deployment have not been confirmed. Do not call these live verified.

## SRI-D snapshot, image incident and PDF behavior

Business content source confirmed by owner:
C:\App_Portable\backend\news_scrapper\runtime\internal_content\contributions.json.

Owner cleaned mock records and updated MD message/title, reported the preview looked correct, and requested exact Linux replacement. contributions.json stores {version:1,items:{record_id:record}}. Preserve record IDs/status. Covers and original documents are separate UUID-named files in internal_content/covers and originals; internal_notifications.json is a separate Linux-owned store.

Existing published AI code-migration story source_document.file points to da32bf2795cd46c99a9082627297c029.pdf. Source_document.name is a display/download filename, not disk path. Restoring an attachment can preserve its ID and stored basename; reimporting creates a different story. Attached bytes do not automatically update saved summary/body/cover.

Actual upload:
- techaxis-srid-20261217_190903.zip, approximately 21MB.
- Uploaded successfully from Windows TEMP to s.vineet@107.108.92.189 home via password/keyboard-interactive SCP.
- SHA256 c275724bcede662bf0683ca6c5404c0842a2b6fa2094d9bf4ed524f1fae273cc.
- Scope contribution JSON + covers + originals, not notifications or an entire runtime.

Guarded installer committed at 5ffd2936e4901469bb866b3d584e9ce05ec08e58:
deploy/linux/install_srid_snapshot.py with tests/test_srid_snapshot_installer.py. Five isolated fixture tests passed, including replacement/private-state preservation, rollback, SHA/missing PDF, unsafe ZIP. It normalizes archive paths, stages before pausing the backend, captures existing standalone Uvicorn settings, backs up scoped components and restarts. Live restart was not tested.

Actual owner execution FAILED in prepare with “code-migration attachment is not a PDF.” This was before backend stop/live replacement. Do not say that installer succeeded or that all source PDFs are corrupt.

Owner explicitly rejected further validation and requested direct copy. A simpler inline copy was issued: ZipFile.extractall into a backup incoming folder; backup old JSON, move media into srid_copy_<timestamp> backup, replace media and atomically publish JSON, refresh .bak. No restart. User then reported no images.

Likely cause identified: Windows ZIP backslash member names may not have been normalized by that simple extraction on Linux. This remains a hypothesis, not a proven archive/live inspection result. A media-only repair was issued to normalize separators and restore cover/original basenames from ZIP; additionally copy missing media from srid_copy_* backups. It leaves cleaned JSON/notifications alone. No terminal repair result or explicit recovered-image confirmation was supplied. Do not repeat destructive folder replacements or claim parity.

Owner later reports original opens in Adobe Reader but fails in browser/internal viewers. A missing conventional header is not enough to declare a protected/desktop-compatible original corrupt. Requested download rather than inline view.

PDF-download patch committed at 6331c5ea56332496ac355c3438aeb0efddd71a9c:
- news-ui/src/sampark/samsung-news/SriDDocumentModal.jsx
- news-ui/src/news-scrapper/components/modals/ArticleModal.jsx

It replaces the explicit inline new-tab + range probe with a complete authenticated fetch and Blob-anchor download preserving original bytes/name. Download PDF / Download Document labels, busy/duplicate-click guard, HTTP error notices and close/record-change cancellation. Existing gateway prefix and expected-principal handling retained. No PDF parsing, conversion, byte repair, backend/config/database/media change.

Share only those two frontend changes with Sampark team for their current deployed frontend rebuild; no Linux backend restart required. Current Phoenix bundle also contains staged Hunt, so do not deploy the whole bundle as an accidental side effect. Actual rollout not confirmed. Portal initiates download; browser/OS decides whether Reader auto-opens. Component checks tested unchanged binary bytes, filename/auth/prefix, no Range/inline/new tab, error statuses, busy/cancellation and JSX; full build/live Sampark test pending.

## Intelligence image incident and last acknowledged full sync

Original December 16 worker edition 155/155 image failures showed corporate MWG authentication redirects. Both old portable and worker probes ran on Windows with system CA enabled and got the same gateway challenge. This was not proof of Linux Internet restrictions causing the worker requests.

Later clean probes: Engadget succeeded; Samsung News read timeout 12s; Android Authority HTTP 403. Earlier smoke tests that copied old payloads combined success with stale errors and were not clean proof. No verification bypass or metadata code fix was introduced.

December 17 genuine worker completion:
- briefing_2026-12-17_11-05-41.json, 168 retained articles.
- Images fetched 68 + already present 49 = 117/168; failed 41; other 10.
- Samsung Chat 137 attempts, 136 successful, 31 cache hits, 1 local BART fallback.
- Cycle complete 11:58:52 IST, duration 3208.7s; next scheduled 15:58:52 was a due time, not observed completion.
- Owner DB check integrity ok, FK errors 0, expected=actual=168, with images117.
- A later good cycle does not retroactively fix earlier failed edition image metadata or prove every URL renders.

Actual controlled sync log at 13:27 IST December 17:
generation 1797494230161657100, snapshot-1797494230161657100.db,
SHA256 7b6673fd7e9d352e7b8dad7b6b36a3b9bba86bd31bf5e40561425ac0a9f06fba,
190935040 bytes, 174 briefings, 23077 occurrences, latest December17 edition.
Transaction committed, Linux checkpoint verified, END-TO-END SYNCHRONIZATION PASSED and SYNCHRONIZATION SUCCESSFUL. This is confirmed controlled sync; later automatic task state, recurrence and unattended reboot/logoff persistence were not pasted.

## Latest run deletion request — avoid accidental repeat

On December18 owner asked to remove latest worker intelligence run record and sync Linux quickly, with no additional standalone validation.

Issued one PowerShell block for Traxon:
- Open existing worker intelligence.db using SQLite URI mode=rw.
- Take online backup under sync/backups/before_latest_removal_<timestamp>.db.
- Enable foreign_keys, BEGIN IMMEDIATE.
- SELECT filename FROM briefings ORDER BY mtime_ns DESC, filename DESC LIMIT 1.
- DELETE that one briefings row; briefing_articles memberships cascade.
- Commit and close, then run existing embedded Python -B .\run_sync.py from worker/sync.
- Stop before sync on a nonzero deletion exit; preserve existing sync transport and generation handling.
- No deletion of every article/version or employee stores; no disabling future worker cycles.

No actual deleted filename, backup path, exit code or replication log was supplied for this command. Owner then said “Great now for the quiz,” so record conversational acceptance only, not verified technical outcome. Never rerun it unless a NEW deletion is explicitly requested.

## Known implementation/deployment limits

- No direct assistant access to the private Windows/Linux hosts; user runs supplied commands. Repository commits are not host deployment evidence.
- Do not publish real .env credentials, employee records, document bodies, original PDFs or restricted PNG artwork to GitHub.
- Hunt still needs real-image DEV review and full build before release approval. Production start date and activation remain unapproved.
- Nine fake entries are DEV-only. Board ranks by duration with deterministic sequential tie-break; no numerical score.
- Content image recovery, exact Linux snapshot parity, PDF-download frontend rollout and latest edition deletion/sync have the evidence gaps above. Do not initiate unrelated checks now: wait for owner's next request.
- No changes to gateway trust, admin IDs, source sync config, reverse transport gates, remote jobs or existing production serving code are implied by this checkpoint.

## Prompt for a fresh chat

Continue Samsung TechAXis on Phoenix. Read docs/TECHAXIS_CURRENT_CONTEXT.md first, then docs/TECHAXIS_DISCOVERY_HUNT.md and docs/TECHAXIS_LINUX_CONTENT_LAUNCH_HANDOFF_2026-12-17.md. Latest feature commit is f80cc002: seven artwork screens SQ00–SQ06, immediate welcome, one-second transitions, connected skip/quit bar, top 10 plus actual user rank and DEV-only demo/image scripts. Hunt is not authorized for Linux/Sampark deployment. Preserve the documented PDF/media incident and issued-but-unverified run-deletion/sync status. Do not repeat old commands; wait for my next task.
