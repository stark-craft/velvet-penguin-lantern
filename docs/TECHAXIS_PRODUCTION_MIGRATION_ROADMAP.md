# TechAXis — Production migration roadmap

Date: 2026-12-10. Owner: Vineet Singh. Source baseline: Phoenix a09768fdbe49fa1042eb4f7581760b81c2f44f8e (test/phoenix-workstation-truth-20261112). This is an engineering plan, not a claim that the changes are implemented or hosts verified. Work only on Phoenix; no main merge, production changes, scheduler activation, data deletion or deployment without the owner's explicit approval.

**Resume work:** read the [live migration checkpoint](TECHAXIS_MIGRATION_PROGRESS.md) for the last verified step and exact next commands. The roadmap is the target plan, not the execution log.

## P0 — Mandatory scheduler cutover / replication source handoff (OWNER APPROVAL REQUIRED)

Owner explicitly raised this as highest priority on 2026-12-10. Never retire App_Portable or activate the new Windows scheduler without this checklist. This gate survives chat/session changes; it is not a scheduled or approved cutover. Target discussed: approximately one week from Dec 10, not a fixed date.

- Current sole authorized production corpus source: `C:\App_Portable\backend\news_scrapper\runtime\intelligence_store\intelligence.db`. Publisher lives at `C:\TechAXis_Worker\sync\publish_intelligence.py` and currently hardcodes that OLD source. New worker is standby; its separate earlier seed is stale by design. Do not accidentally publish it.
- Before cutover, make source path configurable (explicit absolute path, fail closed if missing/unexpected; no automatic fallback or source selection). Confirm actual new worker runtime path from its .env and storage configuration, not a guessed path. Preserve publisher directory, current.json, generation history, SSH credential/host trust, Linux checkpoint and receiver contract.
- Arrange explicit owner-approved maintenance window. Pause automatic publisher/transport, wait for in-flight synchronization to finish, confirm old scheduler idle and stop/disable old generation. Prevent simultaneous production scheduler ownership/duplicate provider quota use; verify old owner lock released and process state. Do not delete the old deployment.
- Take final consistent SQLite online backup of the old authoritative source and coherent latest approved learning/model/seen-registry state. Validate final corpus schema, authoritative marker, integrity, FK and membership counts, content fingerprint, latest edition and canonical share IDs. Seed the new worker's own runtime while it is stopped using controlled backup/restore, preserving IDs, content revisions, deletions and retention. Validate full logical fingerprint parity with final old source. No employee analytics/VOC/preferences/identity transfer.
- Ensure final old-source publication is received/acknowledged on Linux; compare checkpoint and corpus fingerprint. Change ONLY Traxon publisher source configuration to verified new-worker DB, preserve monotonically increasing generation history, and validate that it matches the final old-source corpus before enabling any new generation. Linux receiver, backend, port, employee DBs and Sampark frontend normally require no source-path change.
- Explicitly approve ownership transfer and enable new worker per the documented cutover guard/launcher; old scheduler must remain disabled. Verify first real run and completed publication, including newest edition, source/replica logical fingerprint, stable share IDs, cache visibility, retention, and committed checkpoint advancement; reenable periodic transport only after the source switch is verified. Do not claim success from a process start alone.
- Rollback: stop new scheduler and pause transport first, reconcile the last committed corpus and learning state before restoring old authority, never replay a stale old corpus over Linux with a higher generation. Repoint publisher only to verified reconciled authority, preserve generation history, and verify one active scheduler. Owner approves rollback as well.

## Decisions and sequence

1. Prepare an isolated Windows intelligence-generation worker first; preserve C:\App_Portable and its existing IP-based portal.
2. In parallel with planning only, recover the exact prior Linux migration state using [the read-only recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md). Do not discard the previous Linux deployment. Use the returned report before writing machine-specific Linux commands.
3. Prepare Linux as the Knox application/data-serving backend, with a clean production employee runtime and preserved shared intelligence.
4. Implement and validate the automatic publication/replication and remote-operation contracts, then arrange a single-owner scheduler cutover. The old portal keeps working until an approved transition; no concurrent production generation.
5. Prepare and test the complete news-ui source for Sampark hosting, then hand it over with the SSO and proxy integration contract.
6. Production acceptance, load testing, rollout and rollback readiness.

```mermaid
flowchart TD
 E[Employee] --> S[Sampark SSO and hosted React frontend]
 S <-->|Authenticated same-origin API gateway| L[Linux TechAXis application backend]
 L --> U[(Linux employee data: Knox only)]
 L --> I[(Linux local intelligence.db)]
 L <-->|Approved private publication and remote job contracts| W[Windows worker]
 W --> M[Scheduler / Scrapy / Web Search / Gatekeeper / clustering / Chat]
 M --> P[(Committed source intelligence corpus)]
 O[Existing C:\App_Portable IP portal] -. protected during preparation; transition separately .-> W
```

Sampark never accesses Windows directly. Linux must serve last-known-good local content and employee operations even when the worker is unreachable. Physical networking, ports, service names, paths and approval of the gateway/relay are not yet established by this plan. Current historical Linux endpoint reported in the earlier conversation must be reverified; do not hardcode a remembered IP into the build.

## Stage 1 — Windows traction PC (start here)

### 1.1 Protect and inventory
- Read-only inventory C:\App_Portable: directory layout, START_SENSE.bat, python_embed version and architecture, installed packages, model resolution paths, runtime roots, actual scheduler owner/last run/next run, free disk/RAM, service/listening ports. Record configuration flag names and nonsecret path values only. Never print/copy credentials to chat or GitHub.
- Confirm the existing IP portal works before and after preparation. Do not modify its .env, files, DB, services, listening port or scheduler until a separately approved transition. Make a verified backup; for live SQLite use supported online backup or stop only in an approved maintenance window. Never robocopy live SQLite/WAL or mirror-delete runtime.
- Inventory models and compatible Python dependencies; use existing weights, avoid downloads. Do not assume Windows embedded Python binaries can run on Linux.

### 1.2 Isolated worker folder (proposed, confirm paths)
```text
C:\App_Portable\                     # Existing live deployment untouched
  START_SENSE.bat
  backend\
  frontend\
  python_embed\

C:\TechAXis_Worker\                  # New worker; proposed name
  START_SCHEDULER.bat
  python_embed\                       # Compatible copy, validate launch
  backend\
    .env                              # Separate machine-specific configuration
    main.py
    core\
    news_scrapper\
    venture_lens\
    model_weights\                    # or approved SENSE_MODEL_ROOT
    news_scrapper\runtime\             # Independent worker runtime
    venture_lens\runtime\              # Independent provider/cache runtime
  logs\
  publication\                        # Proposed export staging/manifest
```
Copy only allowlisted compatible dependencies, code and model assets; seed public intelligence via a consistent backup if needed. Do not clone the existing portal's personal stores, access grants, queued user jobs or active locks. Retain the full backend package structure initially because the composition root imports multiple subsystems. No worker frontend needed. Verify config paths resolve inside the new folder (or approved read-only model directories); no write paths to C:\App_Portable. Set up distinct logs and a private control/relay interface only if necessary.

### 1.3 Role controls and startup (engineering required)
- Proposed explicit worker/application role configuration; names to be chosen after audit. Do not assume an existing role flag works on Phoenix. Inspect main.py, core/settings.py, news_scrapper/application.py, scheduler_runtime.py, runtime_safety.py. The code has SCHEDULER_ENABLED, but false only stops automatic due dates; manual POST /scheduler/run, startup trainer and independent adaptive research refresh are separate. The existing scheduler owner lock is per runtime, not distributed. The worker must not serve employee requests; Linux must not independently crawl, retrain or start the generation scheduler. Audit /crawl, /train, /scheduler/run, restore queues, startup/personal URL jobs, research refresh, provider fallback and admin UI actions. Preserve explicit authorized remote features or return a clear unavailable response; no accidental 500 or fallback to local generation.
- Worker startup: dedicated batch file, explicit cwd/absolute paths, version verification, preflight, isolated runtime, logs, one process; no frontend. Initially automatic runs disabled; no production credentials used for duplicate tests. Verify Python embedded environment, model availability, storage permissions, gatekeeper and MiniLM; BART and other optional models by actual code/manifest. Copy training model/dataset only with approved scope, consistent version and no unrelated user data.
- Acceptance: old portal still works; worker preflight succeeds without consuming API quota; no writes to old deployment; roles prevent unintended scheduling and training. Run unit tests and a bounded, explicitly approved fixture/dry run first.

### 1.4 Scheduler ownership transfer (later, not yet)
Existing App_Portable remains sole production generation owner during preparation. A duplicate folder has a separate lock; no two automatic schedulers against shared Samsung quotas. Choose approved migration window with scheduler idle, verify backups, stop/disable old generation using appropriate controls while retaining old serving capability, start new worker as sole owner. If old IP portal must keep receiving updates, choose either current scheduler as temporary producer with Linux read-only sync or build an explicit compatible publication feed for the old portal. Do not assume that two separate databases stay synchronized. Test publication to Linux before transferring ownership; if old portal cannot ingest compatibly, defer transfer or arrange agreed retirement. Rollback: stop new producer before re-enabling old; confirm last completed run and reconcile missed editions; no duplicate job execution.

## Stage 2 — Linux backend (do not execute until recovery report)

### 2.1 Recover existing state and reuse what passed
Run the companion prompt in the old migration chat and return its report. Existing docs/TECHAXIS_DETAILED_ARCHITECTURE.md says Linux feasibility used DEV snapshots, copied model assets, cached Research browsing and Korean translation passed; live research refresh had failed. It describes a planned relay, not verified deployment. Confirm actual host, service commands, paths, systemd/reverse proxy, network/firewall, Python/venv, model checksums, disk, current runtime and branch/source revision. Reuse compatible OS packages, venv, weights, service/proxy configuration where safe. Preserve old service/runtime as rollback; do not wipe Linux, blindly kill processes, expose extra ports, copy Windows venv or overwrite live DB.

### 2.2 Isolated Knox application release and runtime
Propose new versioned release and separate runtime roots on Linux; exact absolute paths/service names from recovery report. Deploy complete Phoenix backend; no worker frontend needed for production but an isolated standalone UI may help approved testing. Set absolute SENSE_MODEL_ROOT, NEWSSCRAPPER_RUNTIME_DIR, VENTURE_LENS_RUNTIME_DIR; merge env rather than copying dev/Windows env. Use Linux-native Python/venv and service supervisor, pinned compatible deps, permissions, secrets, backups and rotation. Do not copy developer's local Knox identity override or private test data.

Known production settings: NEWSSCRAPPER_ENV=production; TECHAXIS_IDENTITY_MODE=sampark_sso (only after verified gateway ready); TECHAXIS_DEV_KNOX_ID empty; TECHAXIS_ADMIN_KNOX_IDS authorized explicit admins; TECHAXIS_SSO_ASSERTION_SECRET supplied securely only if approved HMAC contract; SCHEDULER_ENABLED=false plus new hard application-role guard. UNIFIED_CORPUS_ENABLED=true; authoritative intelligence flags only after valid activated/healthy DB. Never use dev identity on LAN; pre-SSO tests in isolated loopback/test runtime or verified test gateway, not a public bypass. Keep existing production-required secrets separate. Restrict employee API to approved gateway network and authenticated access; protected operations for health/status.

Linux owns employee-specific analytics.db, voc.db, recommendation/viewers, reactions, preferences, saved/hidden, private reports, workflow/permissions, directory, research watchlist, internal contribution/notification data and jobs. Start new Knox employee stores empty; preserve legacy history separately, no blind IP-to-Knox attribution. Business-owned shared contributions/approved documents, images, shared review/region rules and permitted provider cache may be migrated only via explicitly inventoried allowlist and approval. Do not erase valuable nonpersonal content. Missing stores created by backend startup as supported; health-check actual paths. DEV/legacy records never copied into production employee stores.

### 2.3 Corpus seed and stable identities
Authoritative corpus: NEWS_RUNTIME_DIR/intelligence_store/intelligence.db, not all runtime folders. Review docs/INTELLIGENCE_STORAGE_2_MIGRATION.md; source flags/activation marker/health must be verified. Initial seed from authoritative production DB using SQLite online backup or approved offline backup; maintain source article_id/share_id mapping and content revisions/order; validate retention, integrity/foreign keys, counts, latest edition and representative samples. If source is JSON authoritative, inspect actual retained history and explicit migration/activation CLI. Do not reimport frozen JSON after SQLite activation. Do not replace Linux's live DB by copying raw DB/WAL/SHM; seed before exposure or use transactional controlled import later. No migration of analytics/VOC with corpus. Compare historic archive vs current source; no hardcoded counts.

## Stage 3 — Automatic intelligence publication and Linux integration (before frontend handoff)

### 3.1 Design, then implement
Existing scheduler authoritative mode stages final JSON under pending/, commits to intelligence.db and deletes successful staging JSON. Therefore a file-watcher on old history directory alone is wrong. Existing /latest-briefing can be filtered/personalized and is not a full-corpus replication API. /briefing/meta and /status can be freshness hints, not sufficient to replicate all articles. Existing storage assigns IDs locally on new articles; preserve source share IDs explicitly. Read briefing_repository.py, intelligence_store.py, intelligence_migrate.py, article_sharing.py and archive_projection.py before designing importer.

Preferred transport subject to network approval: Linux polls a private authenticated read-only worker publication interface (proposed every five minutes; configurable). Alternate approved push transport if connectivity demands. No SMB/shared live DB, no direct Sampark-to-worker traffic. Worker exports only committed editions from source DB (initial retained corpus and subsequent deltas), explicit manifest with schema version, immutable source run/edition ID, revision, UTC timestamp, content hash/size/count and canonical article/share IDs. Define behavior for revisions/deletions/retention, including gatekeeper restore/remove and approved region corrections; don't silently resurrect hidden/removed content. Use server-to-server auth/TLS with least privilege, private route/network allowlist, timeout/backoff, integrity validation, bounded input and path safety. Never expose worker secrets/credentials or employee data.

Linux stages, validates, imports transactionally into local intelligence.db, preserves identity mappings and order, applies safe retention, advances durable checkpoint only after commit. Replays idempotent; reject hash/schema mismatch; no partial edition exposure. Reader cache/metadata invalidation after committed import only. Preserve last known good when worker down; observability of last sync, age, edition ID, lag, errors, counts and retries. Independent employee writes continue throughout. Test repeated sync, malformed/partial payload, interrupted network, late/changed editions, worker down, process restart, concurrent reads, 30-day retention and stable shared links.

### 3.2 Other cross-host operations
Review actual network access and dependency manifest. Linux reads cached/local data where possible. Samsung Chat/report generation, dossier insight, manual URL briefing, provider refresh, Jira and translation/export may have external or model dependencies. Prior architecture documents describe a planned private relay; do not claim it exists. Define each as local/remote/disabled with honest UI status. Delegate only required, approved operations to worker; keep private employee results and authorization on Linux, minimize transferred payload. Feedback/training: ordinary likes stay on Linux; audit existing mature consensus and Gatekeeper training/restore workflows, explicitly decide approved event relay, eligibility, idempotency and audit; do not send full reaction stores or auto-train from DEV. Jira creation requires durable deduplication, no blind retries. Research provider cache publication should exclude employee watchlists. Linux retains any models genuinely required by local functionality. Do not disable research experience just because scheduler disabled. Design durable authenticated job/ack only where needed.

### 3.3 Acceptance
Worker runs one controlled full cycle, Linux receives committed intelligence while serving last known good, employee state unchanged. Verify old portal continuity, absence of competing scheduler, worker outage/recovery, stale cache messaging and private remote operations. Test actual Linux capacity before production (target 600–800 concurrent users, load with approval and realistic workload). No production cutover before all required dependencies validated.

## Stage 4 — Sampark frontend handover (last)

### 4.1 Correct current API-routing assumption
Phoenix news-ui/vite.config.js sets BACKEND=http://127.0.0.1:8000 for Vite development proxy only. news-ui/src/shared/api/client.js uses API_BASE=""; news-ui/src/news-scrapper/api.js uses BASE=''; both request relative paths. That localhost string does NOT get baked into production requests merely by building Vite. Production relative paths go to the frontend origin; Sampark must route them to Linux. Do not set a workstation address or assume VITE_API_BASE/VITE_API_BASE_URL from .env.example are actually consumed by these clients. No browser database creation; backend creates/writes stores. Browser preferences/caches are namespaced, not authoritative employee stores.

Preferred: Sampark same-origin authenticated gateway, dedicated agreed API prefix (e.g. proposed /techaxis-api, not fixed), routes to Linux with prefix stripped appropriately. Audit all API clients, direct fetch, stream, upload/download, export, attachment/cover/image URLs, /assets collision, deep links, router basename, sampark/index.html, Vite build base and SPA collision routes (e.g. /voc, /scheduler, /for-you). Adapt one centralized API base/prefix with dev default unchanged if gateway requires; test every request path. Do not simply replace localhost with Linux IP; avoid unverified cross-origin CORS/credentials/mixed content. Separate static asset paths from backend uploads. Approved reverse proxy handles authentication, security, CSRF, TLS, request limits, upload/stream timeouts and no shared personalized caches.

### 4.2 SSO contract
Share [TECHAXIS_KNOX_SSO_INTEGRATION.md](TECHAXIS_KNOX_SSO_INTEGRATION.md). Optional single JS seam news-ui/src/sampark/auth/samparkIdentity.js:
```js
window.__TECHAXIS_SAMPARK_IDENTITY__ = { knoxId: authenticatedEmployee.knoxId };
```
Must be per authenticated employee, before mount, reload on account switch. Raw browser ID is not authentication. Sampark gateway verifies session and sends fresh signed assertion per request per existing proposal (or jointly agreed verified alternative). Linux verifies via recommendation/knox_identity.py; no hardcoded employee or signing secret in JS/VITE. Unauthorized direct requests fail closed. Confirm support can implement this before final production config. Share source folder excluding node_modules, dist if not needed, .env files with credentials, caches, test/user data. Pin release commit, include build instructions, verified public config and route contract. Provide Sampark team integration checklist and staging acceptance; they need not change many components.

## Stage 5 — Acceptance and rollout

- Windows: old portal intact; only one production scheduler; independent runtime/permissions, no duplicate quotas.
- Linux: boot, health, seed/sync, restart and outage tests; no generation scheduler/trainer; manual engine routes blocked or safely relayed. All required APIs, translation, export, Research, internal news, VOC, analytics, preferences, follows, reactions, archive, reports and permissions tested; stale/failure scenarios truthful.
- SSO: employee A and B same IP have separate records; same employee across devices stable; no dev fallback; forgery, expired/missing assertion, account switch/cache isolation, admin/non-admin negative tests. Frontend relative routes hit only approved Sampark gateway/Linux, not Windows or developer PC.
- Load test approved 600–800 concurrent users with realistic read/write mix, latency/error and SQLite locking metrics; decide capacity and worker counts from measurement. Avoid duplicate background workers; no production load test without approval.
- Backups, monitor/alerts, release tags/checkpoints, rollback drill. Roll back frontend and backend as compatible pair, preserve user writes; restore coherent corpus if needed. Stop new scheduler before old restarts. Never switch activated SQLite back to stale frozen JSON blindly or merge identities.
- Gate-by-gate owner sign-off. No changes to legacy portal until explicit switch approval. Plan status at commit: DOCUMENTATION ONLY.

## Reference map and evidence
- Current Phoenix main.py composition root; core/settings.py model/runtime roots; news_scrapper/application.py lifespan, scheduler manual routes, SQLite publication; scheduler_runtime.py lock primitives; .env.example.
- docs/TECHAXIS_DETAILED_ARCHITECTURE.md sections 8–10 (prior migration contract, planned relay and exact runtime map); docs/TECHAXIS_HLD.md.
- docs/INTELLIGENCE_STORAGE_2_MIGRATION.md; docs/TECHAXIS_KNOX_SSO_INTEGRATION.md.
- news-ui/vite.config.js; news-ui/src/shared/api/client.js; news-ui/src/news-scrapper/api.js; news-ui/src/shared/api/requestTimeout.js.
- Host details from owner are historical reports, not live inspection. Actual Windows portable layout, installed weights, current runtime, Linux service/network state and Sampark integration details require evidence.

Next session: consult the current checkpoint at the top of TECHAXIS_MIGRATION_PROGRESS.md; historical Stage 1 instructions are not the current resume point.
