# Samsung TechAXis — independent architecture, code and production-readiness audit

**Prepared for:** Astra (owner's selected independent reviewing model)  
**Prepared by:** GPT-6.2, ongoing migration engineering assistant  
**Owner:** Vineet Singh  
**Date:** 2026-12-12 IST; last supplied operational evidence principally 2026-12-11 IST  
**Repository:** stark-craft/velvet-penguin-lantern  
**Only branch:** test/phoenix-workstation-truth-20261112 (Phoenix)  
**Last migration-log commit verified before this brief:** 77527bae0a9e77601408dadaf2c64269251d9bae  
**Mode:** independent read-only review. Produce findings and a repair plan; do not implement or deploy changes.

## 1. Assignment to Astra

You are the independent principal engineer reviewing an internal enterprise intelligence platform that is currently being migrated. The owner wants you to challenge the architecture and inspect the actual Phoenix codebase, not merely summarize this document or confirm previous decisions. GPT-6.2 and the owner will implement your recommendations in their ongoing engineering chat.

Determine what is correct, what is structurally wrong, what is broken or likely broken, what is not yet demonstrably implemented, and what should be changed. Explain why, how the failure would manifest, its impact, and the smallest robust repair. If you recommend a materially different architecture, explain the migration cost and compatibility with our infrastructure constraints; distinguish required repairs from optional optimizations.

**Do not execute destructive commands, modify files, push commits, merge main, start services, issue real Jira tickets, change identity/security configuration, read employee data or secrets, or switch scheduler authority.** This is a review assignment only. Static repository inspection and isolated, non-side-effecting fixture analysis are appropriate. Do not assume access to private Samsung servers or their SSO implementation. If the connector cannot read a source file, identify it as unavailable, not as a missing deployment feature. Do not infer that the owner has applied every command proposed in the prior conversation.

The owner prefers implementation over repeated standalone tests. Recommend only decisive validation gates, with minimal consolidated acceptance checks; this preference does not waive safety or correctness requirements.

### Required evidence discipline

Use the following classifications throughout:
- **Verified source:** actually inspected code, at an exact branch/commit and file/line range.
- **Verified runtime:** supplied terminal evidence, with date, host and observed behavior.
- **Owner-confirmed:** reported Done/ready/working but complete terminal evidence not provided.
- **Issued only:** commands/design supplied, execution not confirmed.
- **Hypothesis:** plausible defect or inference needing a specific check.
- **Unknown/stale:** insufficient or out-of-date evidence.

A documentation commit is not a source deployment. A compilation/import check is not an end-to-end functional test. A successful synthetic fixture is not proof of production data compatibility. An HTTP 200 preflight is not proof of authentication. Do not label a suspected defect as proven until the actual source or evidence supports it.

## 2. Mandatory reading order and baseline

1. [Current migration progress](TECHAXIS_MIGRATION_PROGRESS.md) — live engineering log (~2,200 lines at preparation). Read the current checkpoint, P0 gate, and recent sections first; then use targeted ranges for relevant implementation. Some earlier instructions and even parts of its consolidated header are stale.
2. [Production migration roadmap](TECHAXIS_PRODUCTION_MIGRATION_ROADMAP.md) — intended target, not proof of implementation. Its older hardcoded publisher-path and signed-SSO descriptions are superseded by the progress log.
3. [Knox SSO contract](TECHAXIS_KNOX_SSO_INTEGRATION.md) and [Sampark integration](../news-ui/SAMPARK_INTEGRATION.md).
4. [Historical Linux recovery report](TECHAXIS_LINUX_MIGRATION_RECOVERY_REPORT.md) — useful prior infrastructure inventory, dependencies and feasibility tests, not current production state.
5. [Historical recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md) — background only; do not resume its old plan.
6. Inspect the actual Phoenix source, tests, configuration templates and deployment scripts. Record the reviewed head commit; the branch may have advanced since this brief. Never use main or the older Jira branch as the implementation baseline.
7. Read sections 7–11 below for locally installed scripts and the latest conversation evidence not fully captured in the older progress header.

Important milestone commits (documentation or source as indicated by their diffs): frontend handoff ba2a7bb5958623ff529242a3551b512a0924b8e6; worker preparation 32303a5; simplified Knox implementation/checkpoint e316cbc; consolidated handoff 64ef0bb8636c2ce7972cacca3fc8aa7610b10094; remote queue 86ebab298ac2a7a71ee66dedec1257eefd2403bd; restricted job SSH af3162bdb6bf84cae6bc0ce4dd4a7ba027277cd4; embedded Python import correction b211849add1ead3eba3a0b34d6558916ccd08e94; Report adapters 6bea4f0bde2706ca500ca7d715df64f94973b2c7; Report AST recovery b54524febc53b66fe9d5ae0f55e77478e87193c6; all six adapters fdd7bd8fd486c7e8de3ae3815d35844b87743fea; Sampark ingress evidence e81011df7dbdf8db7e93c1a116c7ac86395cb240; temporary trust exception 77527bae0a9e77601408dadaf2c64269251d9bae. Do not mistake these checkpoint commits for commits containing all local scripts.

## 3. Product background and requirements

Samsung TechAXis (earlier Sense.AI, newsScrapper, TechScout) is an internal technology intelligence portal integrated with Sampark. It discovers, filters, clusters, summarizes and publishes technology news and provides employees with a personalized intelligence experience. It is not just a scraper or a static news site.

Existing product areas to preserve and audit:
- All News, daily intelligence, article dossiers, Why this matters to Samsung, shareable articles, search and archival views.
- For You V2 (unified interest profile, explicit preference wizard, inferred interests, semantic affinity, follows/likes/dislikes, saves and read signals); daily segregation plus trending and followed topics. Personalized and global content must remain distinct.
- Analytics 2.0 (SQLite activity store, per-user and aggregate activity, dwell/session/workspace metrics, restricted user analytics and administrator capabilities); VOC submissions/review/status/notifications.
- Samsung News: SRI-D internal, local and global, date grouping, world explorer, stories/documents/contributions/review and source links.
- Research views including external sources, patents, Hugging Face-related functionality where network policy permits; translations, local models, export workflows, content uploads and internal notifications.
- Create Report: employee-owned editable drafts/history, Ask AI (two questions in rolling six hours), cross-article analysis, detailed Samsung impact, HTML/PDF/DOCX/XLSX/PPTX exports. Automatic analysis and per-article impact must not consume Ask AI quota.
- Create Jira: select articles, generate editable drafts with three facts and 60–100-word insight, review/edit, optionally regenerate insight, publish one approved ticket per article, poll job status and return issue links/warnings.

Earlier six-stage improvement program: (1) caching/instant navigation completed, (2) scheduler stability/parallelism partial and paused, (3) analytics 2.0 implemented, (4) For You V2 implemented, (5) Samsung News Blogs skipped as a standalone stage, (6) VOC redesign implemented. These historical statuses are not full acceptance of the current Knox deployment.

Key operational target: approximately 600–800 simultaneous employees (owner-stated target; measure actual workload, not just connection count). Preserve quick page loads and application availability while crawling, AI generation or Windows connectivity is slow or unavailable. No duplicate production generation, cross-employee leakage, accidental Jira duplicates, or silent stale-source overwrite.

## 4. Infrastructure and authoritative ownership

| Component | Host / path | Responsibility / current status |
|---|---|---|
| DEV Windows | C:\scrappyV3 | Development and UI changes; manually synchronized with Phoenix; not production |
| Existing Traxon Windows | 107.109.202.178; C:\App_Portable | Existing IP-based portal (http://107.109.202.178/sampark); sole authorized scheduler, source corpus, legacy runtime. Must not be disturbed or retired |
| Independent Traxon worker | C:\TechAXis_Worker | Standby headless generation worker plus sync scripts; separate embedded Python and model weights; scheduler and trainer not authorized to run |
| Linux app host | 107.108.92.189:18080, Dell-R660xs-189 | Independent FastAPI application server; local intelligence replica and authoritative employee runtime |
| Sampark | sridconnect.sec.samsung.net (port 120 also reported), IIS gateway peer 107.108.92.69 | Hosts React frontend and owns verified employee authentication; server-to-server forwarding contract |
| Temporary developers | 107.109.201.172 and 107.109.201.188 | Owner-identified workstations; temporary trust exceptions, not production gateways |

Linux release: /data/AUTO/s.vineet/techaxis/releases/production; backend under backend/; .env under backend/.env; runtime under runtime/news_scrapper/; transport under sync/; logs under logs/. Python executable /data/AUTO/s.vineet/techaxis/venv/bin/python. Known previous native Python 3.10.12; Windows embedded Python 3.11.9 and SQLite 3.45.1. Confirm present versions. Windows worker backend at C:\TechAXis_Worker\backend; independent interpreter C:\TechAXis_Worker\python_embed\python.exe. Historic Linux services on other ports exist; do not stop them. Owner generally performs copy/paste PowerShell/Bash, direct file copies/SCP, not a fully automated Git deployment.

Known Linux launch (PID 276404 at Dec 11 check; PID may now differ):

    /data/AUTO/s.vineet/techaxis/venv/bin/python -m uvicorn main:app --host 107.108.92.189 --port 18080 --workers 1 --no-proxy-headers --log-level info

App role is application_server, SCHEDULER_ENABLED=false, SAMSUNG_PIPELINE_ENABLED=false. No proxy-header interpretation for trusted-peer identity. Last confirmed log path at that check: logs/backend_sso_20261211_110635.log. Later restart scripts issued, current PID and startup outcome unknown. Do not assume current process reflects disk source or dotenv.

### Current vs intended topology

Current:
- Old App_Portable generates intelligence; separate worker is seeded standby.
- A restricted Traxon-initiated SSH publisher replicates only shared intelligence into Linux every five minutes.
- Linux serves Sampark application and owns authenticated employee state.
- Reverse feedback and remote AI/Jira execution are staged, disabled/unaccepted.

Target:
```mermaid
flowchart LR
 E[Employee browser] --> S[Sampark SSO + frontend]
 S -->|Authenticated API reverse proxy| L[Linux FastAPI application]
 L --> U[(Employee state and permissions)]
 L --> I[(Local shared intelligence replica)]
 W[Traxon single scheduler worker] --> C[(Authoritative corpus)]
 C -->|Committed snapshots over restricted SSH| I
 U --> A[Aggregate eligible reactions only]
 A -->|Traxon pulls / durable ack| W
 L --> J[(Durable authorized remote jobs)]
 J <-->|Traxon claims / returns results| X[Traxon executor]
 X --> P[Approved Samsung APIs and Jira SSO]
 W --> P
```

The two Windows components in target share finite provider quota and resources; do not treat separate processes as independently entitled to the upstream limit. Linux must remain usable on last-known-good content during worker outage. No Sampark browser directly calls Traxon. Traxon initiates SSH outbound; no extra Windows inbound service or unapproved port. Existing forced-command SSH path must not become arbitrary remote command execution.

## 5. Phoenix source audit map

Start with these known tracked files (check exact paths and discover adjacent modules/tests; list not exhaustive):
- main.py, core/settings.py, core/deployment_role.py, core/storage.py, core/rate_limit.py, core/request_limits.py, core/network_safety.py, core/secure_http.py, .env.example.
- news_scrapper/application.py (large central application, startup/lifespan, scheduler pipeline, retraining, runtime ownership, endpoints), news_scrapper/scheduler_worker.py, deploy/windows/START_SCHEDULER.bat, news_scrapper/intelligence_store.py, tests/test_scheduler_worker.py.
- news_scrapper/adapters/samsung_chat.py and samsung_web_search.py; trace actual crawl, clustering, Gatekeeper, image and publication implementation.
- news_scrapper/recommendation/router.py and adjacent repository/ranking/profile modules, access_control/service.py, identity resolution implementation (discover actual file), analytics/VOC stores, internal_content/storage.py, employee directory, research endpoints and translation/export helpers.
- news_scrapper/reports/{router,service,analysis,impact,document}.py and export modules.
- news_scrapper/jira_integration/{router,jobs,generation,service}.py and actual vendor JiraOps integration (vendor/jira_ops.py not retrievable in Phoenix during previous inspection; inspect owner-approved local version if necessary).
- news-ui/vite.config.js, src/shared/deployment.js, src/shared/api/client.js, src/news-scrapper/api.js, src/sampark/auth/{samparkIdentity.js,SamparkAuthContext.jsx}, requestTimeout.js, shareLinks.js, frontend route tree, report/Jira UI and all raw fetch/upload/download/stream paths. Locate tests and package.json/build configuration.
- Existing tests for activity store, analytics, intelligence migration, identity, recommendations, SSO, network safety and UI. Inspect what they actually assert, fixture boundaries and untested routes.

Audit all entry points and role guard enforcement, not only normal startup. In particular, manual scheduler endpoints, import-time side effects, startup trainer, background research/internal jobs and legacy routes may bypass a lifespan guard. Evaluate whether the central application should be decomposed into domain services/routers incrementally, but avoid a gratuitous rewrite.

## 6. Scheduler, corpus and forward replication

### Generation design

Scrapy discovery -> Samsung Web Search enrichment -> Gatekeeper -> MiniLM semantic fusion/clustering -> Gatekeeper again -> image metadata -> Samsung Chat -> committed publication. Both Samsung Web Search and Samsung Chat are paced at up to three requests/minute each. Prior work identified idle stages and long total runs; scheduler performance work was paused. The owner wants faster generation without violating provider quotas or dropping quality. Review staged producer/consumer pipelining, bounded queues, cancellation, backpressure, per-stage metrics, cache correctness, deterministic deduplication, failure/fallback semantics, replay, and CPU/memory constraints. Never propose bypassing upstream limits.

Gatekeeper uses MiniLM embeddings and a logistic regression classifier, learning dataset and seen registry. Worker has bouncer_model.pkl, trainingData.json and seen_registry.json copied. Offline inference verified previously: PyTorch CPU 2.10.0, scikit-learn 1.6.1, MiniLM output (2,384), classes [0,1]. Worker MiniLM, DistilBART and FLAN-T5 offline inference passed; Linux FLAN-T5 weights absent/nonfatal at last startup. Other historical model directories include sentiment and translation. Review dependencies, actual local-only model loading, model artifact trust, reproducible environment and safe promotion of trained model. Do not assume every model is available on every host.

Worker precheck showed 192 briefings / 25,162 occurrences, latest briefing_2026-12-10_07-19-03.json; no server started; role tests reported 5 pass. This is an old seed, not current authority. START_SCHEDULER.bat defaults to --check; --run guarded by SCHEDULER_ENABLED, TECHAXIS_WORKER_CUTOVER_APPROVED and legacy scheduler lock anchor. Audit compatibility of actual legacy/worker locks, not simply presence of flags.

### SQLite corpus

Authoritative shared database: C:\App_Portable\backend\news_scrapper\runtime\intelligence_store\intelligence.db. Briefing JSON files are still relevant archival/import sources. SQLite schema includes articles, article_versions, briefings(filename,mtime_ns,file_size,payload_hash,article_count...), briefing_articles(filename,position,version_id...), intelligence_metadata. Canonical IDs/version records, membership integrity and 30-day retention are central. New worker seed same relative path under its backend. Linux replica under production/runtime/news_scrapper/intelligence_store/intelligence.db.

Relevant flags: INTELLIGENCE_SQLITE_AUTHORITATIVE=true; INTELLIGENCE_SQLITE_SHADOW_ENABLED=false; UNIFIED_CORPUS_ENABLED=true. Exact running flags must be verified. Authoritative marker is positive decimal timestamp string from activate(). Latest selection uses mtime_ns DESC, filename DESC and ordinarily article_count>0 for visible latest. Review all archive, latest, shared dossier, personalization and search readers for stable IDs, correct retention, caching invalidation and database access consistency.

### Forward publication implementation and evidence

- Traxon sync/publish_intelligence.py reads explicit absolute source path in sync/sync_config.json, currently old App_Portable, not standby worker. Consistent SQLite online backup, logical corpus fingerprint, monotonically increasing publication generation, immutable snapshot/manifest, checksum and size. Unchanged corpus skips generation.
- sync/send_intelligence.py streams fixed protocol over approved restricted SSH key, checks remote generation/hash; strict host checking, BatchMode and IdentitiesOnly. Key filename techaxis_sync under sync/ssh; no private key contents in this brief. Dedicated forced command restricted by source IP, no shell/port forwarding intended. Same key rejected whoami in actual test.
- Linux production/sync/ssh_receiver.py fixed status/receive protocol; alarm/time bounds, lock, checksum/manifest checks; replication logic transactionally imports shared corpus and advances replica_checkpoint (see deployed replicate_intelligence.py). Same generation replay skipped; truncated transfer rejected without checkpoint advancement. Review crash atomicity, source/manifest binding, monotonic generations, source lineage, storage pressure, stale backup recovery, rollback and restricted filesystem/SSH ownership.
- TechAXis-Intelligence-Sync Windows scheduled task uses run_sync.py and independent worker Python; every 5 minutes, current interactive user, Limited, IgnoreNew, StartWhenAvailable, 25-minute limit. Runner serialized lock, rotating log 2 MiB x five backups, publisher timeout 300s, sender 900s, retains three acknowledged snapshots. Actual natural recurrence and unchanged skip verified. Logoff/reboot/approved unattended execution not proved.
- Verified real new generation: 1796959940103526600, 196 briefings, 25,884 occurrences, latest briefing_2026-12-11_03-52-28.json, 187,191,296 bytes. Running Linux signed API /briefing/meta and /latest-briefing showed that edition and 128 articles without restart.
- Later verified Linux startup 197 briefings / 26,048 occurrences, latest briefing_2026-12-11_09-50-03.json. Last supplied SSH checkpoint 1796965515897326800 (SHA256 eed1c982a9b0af5b6207a6c2560f5e8bf86ff68db1198cd298ecd25f5e5fbdb4); last supplied forward task result 0 at 13:15:14 IST Dec 11. These are historical, not current corpus counts.
- Later the owner explicitly asked to remove the latest old-source briefing and synchronize that exact updated snapshot. An SQL deletion command (foreign_keys ON, latest by mtime_ns/filename, DELETE FROM briefings) and Start-ScheduledTask -TaskName TechAXis-Intelligence-Sync were issued. No deletion filename, command output or new checkpoint was supplied. Do not claim this deletion or replication happened. Original JSON was deliberately not removed. Review whether an importer can resurrect it, whether orphan versions need cleanup, whether publication fingerprint includes deletions, and whether the frontend cache reflects a backwards latest edition. Design reversible, explicit correction/tombstone semantics and prevent accidental deletion/reappearance. Do not repeat destructive operation during review.

**Audit question:** Is full SQLite snapshot publication every changed run (not every poll) correct at actual size/growth and network availability? Compare incremental replication only if worthwhile; preservation of stable IDs, updates, deletions, atomicity and rollback matters more than fashion. Verify Linux readers do not block excessively on replica transaction and employee data never enters snapshot.

## 7. Identity, Sampark and data boundary — urgent review

### Contract and recent evidence

Initially IP/browser profiles; new mode sampark_sso maps validated Knox ID to knox + SHA256(normalized lowercase ID). Legacy history cannot be reliably attributed to people and must not be relabelled or copied indiscriminately. Auth modes signed_assertion (retained stronger rollback contract) and trusted_gateway (simplified at Sampark request; no HMAC/timestamp required). Trusted gateway must authenticate each request, strip all browser-supplied identity header instances/case variants and set exactly one X-TechAXis-Knox-ID from server-side session. Restrict immediate TCP peer, protected server-to-server transport, CSRF for writes, no browser-derived credentials, no forwarded-IP trust. Frontend optional window.__TECHAXIS_SAMPARK_IDENTITY__ = {knoxId: ...} is a noncredential consistency hint only; authoritative profile/capability response determines employee. Full reload on logout/switch and no personalized caching across users.

Original trusted peer 107.108.92.69. Direct missing identity, forged Knox and forged X-Forwarded-For returned 401 in earlier negative tests. Those were not positive production gateway tests.

Dec 11 incident:
- Frontend network tab reported localhost:3000/techaxis-api/viewer/profile during development. Relative browser URL is normal if proxied. Logs proved actual GET /viewer/profile and /access-control/capabilities 401 from 107.109.201.172 and .188. Owner identified these as developer PCs. getent hosts returned no names.
- Owner explicitly requested temporary addition of both PCs. On-disk .env confirmed TECHAXIS_SSO_TRUSTED_GATEWAY_IPS=107.108.92.69,107.109.201.188,107.109.201.172; role application_server, disabled scheduler and Samsung pipeline, no sync *ENABLED markers, PID 276404 old process and expected cwd. Restart commands issued. Owner later reported both developer environments working after change, but built/deployed Sampark link remains unauthorized. Actual latest restart/PID and effective configuration not provided.
- Sampark gateway .69 logs OPTIONS /track, /viewer/profile, /access-control/capabilities, /viewer/recommendation-status, /viewer/saved 200; subsequent GET/POST on same paths 401. This proves CORS preflight accepted and routing to Linux for those requests, not authenticated identity. Likely missing/empty/duplicate/malformed or inconsistent Knox header, or gateway session mapping issue. Confirm deployed middleware and actual safe header-presence/validation reason; do not assert exact cause without evidence.
- Original CORS origins localhost:3000 and https://sridconnect.sec.samsung.net. Owner requested also HTTPS port 120; issued .env edit to exact three origins (http://localhost:3000,https://sridconnect.sec.samsung.net,https://sridconnect.sec.samsung.net:120) and restart/read-only check scripts. No final terminal output confirms this latest edit or restart. Earlier CORS 400s and later OPTIONS 200s refer to different requests.
- Sampark team changed Vite backend constant in their own copy from http://127.0.0.1:8000 to Linux. Phoenix constant remains development target at inspected snapshot. Development Vite proxy is not production reverse proxy; build defaults to same-origin /techaxis-api, prefix stripped before Linux. UI root /; dev-only legacy route /quartz-vault-7e91c2 defined in news-ui/src/shared/deployment.js line 16 and handled by vite.config.js. Production build must not expose legacy route. Sampark's modified source, build options and IIS configuration not supplied.

**Critical security concern:** temporary developer trust on a production employee backend allows any process on those trusted hosts to assert arbitrary Knox IDs if network access and header construction are possible. Developer success is not proof of SSO. Recommend restoring gateway-only trust promptly, isolating development testing with synthetic identities/data, and assessing whether temporary exposure requires security review. Do not instruct the owner to weaken auth, enable wildcard CORS, trust client IP via X-Forwarded-For or log Knox IDs/tokens to diagnose. Review exact auth failure branches, middleware ordering, session/CSRF, role checks, same-origin proxy, CORS origin semantics, caching, account switch, header injection and duplicate handling. Compare signed assertion versus protected gateway including replay, secret rotation, network approval and operational simplicity. Provide a concise actionable handoff for Sampark developers, including required upstream, paths, session-derived header and acceptance criteria. Separate backend fixes from external gateway work.

### Employee persistence

Linux alone owns analytics.db, voc.db, directory/access-control/audit, viewer_profiles.json, viewer_saved_store.json, viewer_hidden_store.json, viewer_personalization.json, recommendation/viewers and reactions.json, private_reports.json, internal_content contributions/notifications/uploads, research watchlists and new remote jobs/results. Actual storage paths and schema must be verified from code/runtime. Legacy files may have analogous names but are not employee authority for Knox mode. Historic IP-based portal and its data remain unchanged. No employee DB transfer to worker. Worker may need limited approved report/Jira execution payload (see section 9); free-text may contain sensitive data even without owner ID. Treat privacy, classification, minimization, purpose, retention, encryption/transport, backups and access controls as architecture requirements, not merely stripping a username.

Review all employee-facing endpoints for owner scoping and capability checks (including downloads, shared links, uploads, streaming, internal review, analytics admin, access management, report and Jira poll IDs), default-deny behavior, old viewer overrides/cookies, access bootstrap, request races, persistence and restore. Verify two synthetic users + admin/non-admin, restart durability and separation of replica replacement from employee files.

## 8. Reverse feedback — local staged implementation contract and risks

Purpose: use aggregated employee reactions to improve the independent worker's Gatekeeper after approved scheduler cutover. No raw user identity, reaction list, preferences, analytics or entire employee DB leaves Linux. Follows personalize recommendations; do not automatically turn follows into Gatekeeper votes without a policy.

Linux production/sync/feedback local modules (not assume tracked): consensus.py, eligibility.py, reaction_snapshot.py, feedback_queue.py, produce_feedback.py, export_guard.py, production_feedback_ssh.py; fixture transport under ssh_fixture_v1/feedback_transport.py (confirm actual directory). Data:
- consensus canonical knox hash principals, default min 5 distinct voters and 0.70 agreement, labels interested/not_interested, deterministic aggregate fingerprint. Effective running configuration not proved.
- eligibility scans latest observed occurrence, shared/public permitted corpus only; reject ambiguous IDs, removed/restricted/internal/private content. Read-only corpus check 5,417 eligible, zero ambiguous at that time. Corrected latest-occurrence logic and authoritative marker.
- Strict reaction snapshot max 128 MiB, reject duplicate JSON keys/schema errors. Store absent at last check; no real feedback exported.
- Queue durable revisions, immutable pending batches, aggregate upserts/retractions, stream identity, digest, acknowledgement. preserve_missing=True holds history when article/reaction mapping absent (retention versus intentional invalidation); current eligible article with explicit lost consensus retracts. Guard blocks pending upsert when article no longer eligible, content differs or fingerprint mismatches. Retraction can reference canonical identifier without article body. No silent revision skipping or rewriting an issued batch.
- SSH feedback-pull / feedback-ack guarded by Linux LOCAL_QUEUE_ENABLED + FEEDBACK_EXPORT_ENABLED. On-demand producer under lock, JSON stdout only (diagnostics stderr), first absent snapshot no-op; established queue missing snapshot must fail closed. Earlier exact-text patch of missing-snapshot behavior may not have matched actual source; inspect. Batch max 100 events / ~8 MiB; client capture_output before size check is not a true streaming bound. Ack shape validation and duplicate key/type strictness need review.
- Traxon sync/feedback/production/pull_feedback.py, production_inbox.db, explicit FEEDBACK_RECEIVE_ENABLED; TechAXis-Feedback-Sync task registered disabled, every five min, interactive principal, IgnoreNew, 4-min limit. Synthetic actual cross-host receipt, withheld ack/replay and final ack passed using fixture path. Production schema/protocol compatibility not proven.
- Worker backend/news_scrapper/remote_feedback_training.py staged scheduler-completion hook with scheduler-only role, owned runtime, unified mode, explicit FEEDBACK_TRAINING_ENABLED. Reads durable inbox latest revision per article, writes distinct remote_reaction_consensus rows before manual/historical rows (trainer last-row dedup precedence), atomic fsync trainingData.json then applied flags; uses existing coalesced retrain/digest recovery, no independent trainer. Expected inbox schema feedback_stream(id,stream_id), feedback_inbox(event_id,article_id,revision,payload,applied) requires actual compatibility check. All five isolated fixture assertions passed (add, preserve existing, replay, replace, retract only remote rows). Reverse task Disabled, training marker False at last supplied evidence. No real model training or real feedback delivery.

Audit: explicit invalidation vs expiry, stale pending-batch resolution without violating stream/revision continuity, poisoning/consensus manipulation, minimum anonymity/rare article leakage, model quality evaluation and rollback, exact queue schema/protocol, strict bounded payloads, replay after crash between JSON and SQLite, concurrency with manual vote/retrain, stream loss/restore, effective config drift, worker scheduler lock/role. Propose one combined synthetic transport-to-materialization acceptance with fault injection, before approved live activation. No real reaction export or training in audit.

## 9. Remote Report/Jira execution — local implementation contract and suspected defects

This is migration stage 7.6. Much of the following is **issued local code, not committed Phoenix source**. The exact files must be gathered before claiming code-level verification. This detailed contract is included so you can review the design and identify hazards even without host access.

### 9.1 Linux queue and transport (7.6.1–2)

Location production/backend/news_scrapper/remote_execution/{job_queue,job_ssh,report_bridge}.py; fixed production/runtime/news_scrapper/remote_jobs.db; queue not initialized by issued installation. job_queue.py schema:
- remote_jobs(job_id PK, owner, request_id, operation, payload, payload_hash, status, attempt, claim_token, lease_until, result, created_at, updated_at; UNIQUE(owner,operation,request_id)).
- Allowed report.ask, report.analysis, report.impact, jira.draft, jira.insight, jira.publish. Only jira.publish external write.
- JSON sorted keys/compact UTF-8/no NaN, 4 MiB payload/result cap, SHA-256, UUID hex. SQLite BEGIN IMMEDIATE, WAL, synchronous FULL on each transaction. Same owner/operation/request ID and same payload returns previous ID; conflicting payload rejected.
- Claim oldest queued; expired claimed non-write requeued up to 3 attempts; exhausted failed; expired Jira publish unknown, never automatically requeued. Default lease 900s. Claim returns job ID, operation, payload/hash, token, attempt, lease but no owner. finish accepts succeeded/failed/unknown, token checked, external failed converted unknown, duplicate exact terminal result idempotent, conflicting replay rejected; owner-local get_job.
- SSH job-claim (empty stdin) and job-result (exact job_id,claim_token,status,result fields; 32 hex IDs, strict JSON) gated by sync/REMOTE_JOBS_ENABLED and existing DB. Reuse fixed receiver dispatch, no new service. Response max wire bytes 4 MiB+65536. Existing status/receive and feedback commands retained. Queue fixture final readiness owner-confirmed; transport installation owner-confirmed.

Review and repair: schema versioning/migrations, operation-specific validation before enqueue and after receipt, max queue depth/owner quotas/TTL, read path writer locks, claim fairness and atomic lease handling, stale claims and clock skew, crashed worker recovery, lease renewal or enforced bounded operation lifetime, retry policy for transient failures vs timeout, unknown resolution, terminal result schema, safe stale result handling, output-size limits before allocation, strict wire ack, disabled operation gate at claim (not merely submit), shared SSH lock/concurrency and role boundary. Ensure job/status polling never leaks data.

### 9.2 Traxon executor (7.6.3)

Local C:\TechAXis_Worker\sync\remote_execution\executor.py, adapters.py, report_adapters.py, jira_remote_adapters.py. Journal execution_journal.db primary key(job_id,claim_token), operation/payload_hash/state/result/updated_at. Disabled marker REMOTE_EXECUTOR_ENABLED. Requires exactly all six handlers registered. Single-instance Windows msvcrt lock; at most one job per invocation. SSH via existing restricted key and fixed command, strict host validation, 90s subprocess timeout; reads result using capture_output then checks length. Validate claim IDs, exact fields, operation, payload digest, attempt 1..3, lease > current+30s. Persist running intent before calling adapter, persist ready result before delivering, send before claiming next. Recovery: running nonwrite abandoned (Linux lease governs retry), running Jira marked unknown; prior attempt of same Jira job never executes again. Stale nonwrite result marked stale if explicit server stale-token error; other delivery failures may block subsequent claims. Clear result after successful ack. Registry import failed with embedded Python ModuleNotFoundError; explicit local sys.path correction confirmed ready. All six adapters owner-confirmed registered. No automatic executor scheduled yet, no real provider calls proven.

Audit: Windows embedded path and dotenv loading, process crash and hard timeout, journal durability/retention and cleanup of private content including stale results, duplicate claim and lost claim reply, result delivery and poison outbox head, actual provider rate-limiting across processes, one-job-per-invocation throughput versus expected latency, scheduling identity/logoff, provider credential/network scope, allowlist, no arbitrary code execution. Do not enable executor until genuine fixtures and shared quota plan.

### 9.3 Reports (7.6.4)

Existing Phoenix reports/service.py uses JsonStore private_reports.json, per-owner rolling WINDOW=6 hours LIMIT=2, reserves request ID before provider execution; cached result replay, failures consume quota. analysis.py and impact.py per-owner caches + in-memory Future dedup; preserve prompts/results; impact returns impact string from a set of accepted fields. Drafts/history and local export stay Linux. Report router checks owner capability; verify all route paths.

Issued Traxon report handlers: report.ask receives question<=2000 and context<=30000 (Web Search then Chat) OR fixed server-built impact prompt<=40000 (Chat only); returns answer/replacement <=16000 and up to 8 original Web Search refs. report.analysis takes server-built prompt <=1,000,000 chars -> analysis<=20000. report.impact takes prompt<=40000 -> impact<=20000. No owner included in claim. Existing core.settings loads worker .env; reuse original Samsung adapters, avoid inventing sources.
Issued Linux report_bridge.py requires REMOTE_JOBS_ENABLED + REPORT_REMOTE_ENABLED; stable Ask request ID, dedup analysis by owner/operation/payload hash, success reusable six hours, failed cooldown 30s; synchronous wait max 90s, eight semaphore waiters, poll SQLite each second. Queued response HTTP 503 + Retry-After 5/job_id on timeout or saturation; durable job remains. Ask reserves in existing JsonStore with remote_payload_hash then submit, caches result and returns quota; same ID with differing digest conflict. Analysis/impact original prompt/cache intended preserved. Initial exact-text patch failed on actual deployed impact.py before any of three service writes. Recovery AST patch validated bridge/disabled markers, replaced Ask function, replaced actual Chat call expression by synthetic {'content': json.dumps(execute(...))}, retained original chat.extract_json and existing local parsing/config/cache. All candidates compile before write with backups/rollback. Owner replied Done; no live API verification. The recovery did NOT necessarily preserve original exception status (existing broad exception handler may turn pending 503 into 502); inspect exact deployed source.

High-priority review: frontend request timeout and stable-ID retry (a 90s wait with unscheduled/slow worker can exhaust web threads and create duplicate questions); use asynchronous 202+poll job contract or bounded long-poll with explicit compatible UI migration. Quota/queue reservation cross-store atomicity and recovery, legacy cached questions lacking hash, six-hour expiry vs indefinitely queued job, conflicting payload/replay after restart, cached impact/result shape and missing replacement validation, bounded prompt/privacy classification, source URL normalization, Ask Web Search query leakage, owner access revocation while queued, fair provider budget. Check real UI contract and gateway timeouts; avoid declaring unchanged behavior simply because successful JSON keys match. Linux must serve non-AI report editing/exports during worker outage.

### 9.4 Jira (7.6.5)

Phoenix jobs.py currently keeps groups in process-local _JOBS and ThreadPoolExecutor(max_workers=1); persistent jira_news_issues.sqlite3 maps article identity to successful issue key/url. Original generation.py can retry 429 up to 12 times with long sleeps; service.py uses vendor JiraOps/SSO shared CDP Chrome and _authenticated_jira_username; create_news_ticket creates issue before image attach/update and returns key with image warnings. Existing direct /jira/news-tickets and draft/insight/publish/poll routes use review.news.submit capability and rate limits. Vendor source not available through Phoenix fetch; underlying POST retry behavior unknown.

Issued Traxon jira_remote_adapters.py: validate allowlisted fields/size, sources and 3 facts/insight, reuse generation.generate_draft/editable_fallback/regenerate_insight with MAX_ATTEMPTS=1 to avoid long retry sleeps; publish one approved article using fixed configured JIRA_NEWS_PROJECT/JIRA_NEWS_ISSUE_TYPE and JIRA_NEWS_ENABLED plus separate JIRA_PUBLISH_ENABLED marker. Ledger jira_publication.db keyed project + article identity (normalized source URL or original headline/source/date hash). BEGIN IMMEDIATE persist pending before create; confirmed valid project/key -> created/result; ambiguous exception -> unknown, pending/unknown blocked, created returns existing issue. This ledger is not proof of exactly-once external writes and cannot see pre-migration creates unless reconciled. Registry all six ready owner-confirmed.

Linux Jira integration 7.6.5B commands issued, NOT confirmed by owner. Local intended news_scrapper/jira_integration/remote_jobs.py plus router AST change. Same remote_jobs.db, jira_groups(id,owner,kind,parent,request_hash,created_at), jira_group_items(group_id,item_index,job_id UNIQUE); unique publish group per owner+parent. Atomic group+children transaction, up to 30 selected articles, four global active groups. Each child uses fixed operation and bounded normalized article/draft payload. Persistent polling reconstructs existing UI shape (id,kind,parent,state,total,completed,entries,current,retry_at,created_at,updated_at); draft result fallback empty factual fields/manual review; insight must satisfy length; publication result key/link checked and unknown displayed as failed/reconciliation-required. Authorized parent/owner, review edits validated, original title preserved. Draft dedup short window, publication same request hash returns existing; conflicting publish rejected. Legacy direct endpoint staged HTTP 410, no local provider fallback. Require REMOTE_JOBS_ENABLED + JIRA_REMOTE_ENABLED; publishing additionally JIRA_REMOTE_PUBLISH_ENABLED on Linux. Windows publish marker separate. Installation script compiled staged files and would back up router; no output confirms installation. Do not assume it is deployed.

Audit: migrate existing issue mapping (including earlier direct creates and project scope), canonical identity collision/URL normalization and edited title fallback, durable business-level idempotency marker/search in Jira, authenticated service account and assignee/actor audit, unknown outcome reconciliation (including crash after external create before ledger/key receipt, attachments failure, lost response and job expiry), vendor internal retry audit, approval/revocation and cancellation semantics, immutable approved payload, concurrent duplicate publication across users/parent groups, actual project URL validation and SSRF-safe media handling, rate limits and privacy. Reconciliation must never blindly retry create after timeout. Design a manual/operator recovery workflow, not just permanent stuck unknown. Ensure disabled gates apply to already-queued work and every alternate path. Compare UI expected index/status shape and legacy compatibility; user wants draft generation/publish behavior retained, not arbitrary feature removal.

## 10. Source provenance and build/deployment gap (mandatory audit output)

Phoenix is the intended source of truth, but the engineering process created numerous live/staged scripts and patches manually on Windows and Linux. Many are not in Phoenix. The earlier exact-text patch failure is evidence of source drift. Do not falsely certify deployment parity from static review.

Produce a prioritized source collection manifest (absolute host path, expected repo-relative destination, local SHA-256, approved sanitized source only, no secrets/runtime DBs). At minimum:
- Linux sync/ssh_receiver.py, replicate_intelligence.py (locate), all production feedback modules and fixture protocol modules, remote_execution/*.py, actual reports/{service,analysis,impact}.py, jira_integration/{router,remote_jobs}.py if present, application.py, core/deployment_role.py, identity/CORS middleware/config templates and launch wrapper.
- Traxon worker sync/{publish_intelligence,send_intelligence,run_sync}.py and sanitized sync_config schema/template; feedback production client and inbox modules; remote_execution/{executor,adapters,report_adapters,jira_remote_adapters}.py; worker remote_feedback_training.py, patched application.py, START_SCHEDULER.bat, task definitions (sanitize identity and paths as appropriate), vendor JiraOps source where approved.
- Sampark team actual modified frontend diff/build metadata, Vite and gateway configuration contract (no session secret/cookie/employee identity), installed source hashes and running release hash.

Recommend a reproducible versioned deployment bundle/manifest, role-specific config schemas, CI smoke tests and migration/version/rollback scripts. Preserve local differences before merging them; never overwrite live files with assumed branch content. Audit safe permissions, logs/redaction, backup strategy, dependency/model pinning and license/policy, artifact integrity, release atomics and process supervision. Keep production facts separate from templates; don't commit passwords, keys, tokens, real employee records, raw request bodies or full environment dumps. Owner will obtain sanitized missing artifacts; give exact minimal read-only inventory/hash commands if needed, not a large blanket source upload.

## 11. Remaining rollout gates and P0

- Sampark positive end-to-end authentication, gateway-only trusted peers, approved protected upstream and ingress, two distinct users and role isolation, client identity override rejection. CORS not a substitute. Remove temporary developer trust before real employee use.
- Confirm actual Linux process/release, current source and flags; verify whether Jira 7.6.5B patch applied and whether later restarts loaded staged disabled Report/Jira changes. Non-AI feature regression risk.
- Close source provenance gap; fix high-priority architecture/code defects before enabling remote operations.
- Complete reverse feedback invariants and remote execution worker scheduling, shared provider quota, bounded timeouts, lifecycle, storage and reconciliation. One combined synthetic cross-host acceptance before real activation; staged markers must remain off until approved.
- Linux employee store isolation, durability/restart, backup and restore independent of corpus. Fresh replica visibility including corrected/deleted edition.
- Capacity: 600–800 concurrent target, measure p50/p95/p99, errors, threadpool saturation, DB lock/write contention, CPU/memory, request concurrency, personalization/cache behavior and AI job throughput. Existing one Uvicorn worker is not inherently wrong or proof of target capacity; multiple workers can break process-local locks/JsonStore, analytics, startup tasks and shared provider pacing. Recommend justified scaling path with explicit shared state/transaction boundaries.
- Approved unattended service/task identity, startup recovery, SSH agent/host keys, disk quotas, observability, backups, incident response and rollback drills.
- **P0 scheduler authority handoff requires explicit owner approval:** pause publisher and drain in-flight, quiesce/stop old scheduler, take final consistent shared corpus backup and coherent model/training/seen state, seed independent worker without employee state, compare final fingerprints/canonical IDs, commit final old-source snapshot to Linux, change only configured publisher source preserving generation history, verify equal starting state, then activate only new scheduler with lock/role guard. Verify first real new publication and Linux API/cache view. Rollback stops new worker first, reconciles newest corpus/learning state before restoring old authority, never overwrites newer Linux with stale data at higher generation. Preserve old App_Portable deployment until separately authorized retirement.

No approved cutover, real reverse training, real remote execution or real Jira publication is established in this brief.

## 12. Required Astra deliverable (send to GPT-6.2 and owner)

Produce an engineering audit report, preferably Markdown, with the following exact sections:

1. **Executive verdict:** separate architecture soundness, Phoenix source quality, actual deployment confidence, security and production readiness. No arbitrary percentage without denominator/evidence.
2. **Evidence and scope:** reviewed head commit, inspected files/lines, unavailable source, assumptions, host artifacts required. Summarize intended vs actual topology and authority in a diagram.
3. **What is already good and should be preserved:** verified or defensible decisions with reasoning.
4. **Ranked findings table:** ID, severity P0/P1/P2/P3 (critical release blocker/high/medium/low), component, evidence status, source path+line/symbol, failure scenario, root cause, impact, exact recommended fix, dependency, essential validation, rollback. Mark hypotheses and separate source defects from external integration issues. Do not fabricate line numbers for local uncollected files.
5. **Detailed repairs:** concrete affected files/functions, minimal patch strategy or pseudocode, schema and API compatibility, safe migrations, fault-handling, security and observability. Where code is available, give specific replacement/diff suggestions; where missing, give precise read-only evidence requests. Do not actually apply them.
6. **Sampark handoff:** why development works but deployed gateway fails; distinguish observed fact from hypothesis; precise production reverse-proxy/SSO contract and diagnostic/acceptance criteria for support; address temporary trust risk. No security bypass.
7. **Corrected target architecture:** recommend whether to retain SQLite snapshot replication, restricted SSH queues, Linux single application authority and Windows worker, or propose justified alternatives within internal network/service constraints. Include trust boundaries, data ownership, provider quota scheduling, durability/failure modes, scaling and operational lifecycle.
8. **Ordered implementation roadmap:** group work by host and dependency; P0 immediate containment, P1 architecture/source fixes, integration, consolidated acceptance, approved cutover. For every item state prerequisites, deliverable, acceptance and rollback. Distinguish cannot proceed without missing source vs work that can proceed.
9. **Handoff checklist for GPT-6.2:** smallest next engineering action, then ordered subsequent actions. Explicitly list what must not be activated/deleted/restarted. Keep owner workflow practical: one implementation milestone at a time, only meaningful validation and document each verified milestone in Phoenix.

Be skeptical of the previous assistant's decisions, including this brief's proposed risk list. Find additional defects by independently tracing code and invariants. If a component is correct, explain why it is correct and what evidence supports that conclusion. If something is wrong, explain exactly how to fix it rather than saying "improve security", "add tests" or "use microservices". Give alternatives only where tradeoffs materially matter. The objective is a defensible, maintainable production architecture and concrete repair plan, not an endorsement of prior work.

**End of audit assignment. Do not perform the repair work; return the report.**
