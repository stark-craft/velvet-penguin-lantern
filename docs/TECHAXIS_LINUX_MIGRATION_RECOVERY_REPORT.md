# TechAXis — Linux Migration Recovery Report

**Recovery date:** 10 December 2026  
**Previous engineering conversation:** Tenacity 3.0  
**Repository:** stark-craft/velvet-penguin-lantern  
**Branch:** test/phoenix-workstation-truth-20261112

This is a historical, read-only recovery report for reconciliation with the new production migration roadmap. It is not an instruction to resume the old IP-based migration. See [recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md), [production roadmap](TECHAXIS_PRODUCTION_MIGRATION_ROADMAP.md), and [current migration progress](TECHAXIS_MIGRATION_PROGRESS.md). The report captures the previous engineering conversation; newer master-roadmap checkpoints take precedence.

Evidence classifications:

- **VERIFIED:** Supported by actual command output.
- **REPORTED:** Confirmed by the owner or recorded in previous engineering context.
- **PLANNED:** Designed but not implemented.
- **FAILED:** Tested unsuccessfully.
- **UNKNOWN:** Insufficient evidence.
- **STALE:** Previously verified but not confirmed in the current environment.

## 1. Executive summary

The previous migration successfully established an independent, functioning TechAXis application deployment on Linux.

This was not merely a frontend proxy to the Windows application. Linux was running its own:

- FastAPI backend and Uvicorn server.
- Compiled React frontend.
- Python environment and dependencies.
- Local AI models.
- Intelligence database.
- Analytics and VOC databases.
- Personalization and recommendation state.
- Local translation and document export functionality.

The Linux deployment operated using temporary DEV data and legacy viewer identity. The scheduler and Gatekeeper training ownership were deliberately disabled.

The owner described the Linux application performance as:

> It is lightening fast 😳

### Exact last checkpoint

| Milestone | Status |
|---|---|
| Linux infrastructure preparation | VERIFIED |
| Offline dependency installation | REPORTED |
| Backend/frontend deployment | REPORTED |
| Local model transfer | REPORTED |
| Application-only isolation | REPORTED |
| DEV database migration | REPORTED |
| Linux application startup | REPORTED |
| Functional feasibility testing | REPORTED |
| Review Queue identity correction | REPORTED |
| Production Traxon DB inspection | VERIFIED |
| Linux-to-Traxon connectivity | VERIFIED |
| Production snapshot creation for Linux | PLANNED |
| Production snapshot installation on Linux | Not performed in this conversation |
| Automated synchronization | Not implemented |
| Remote enterprise API relay | Not implemented |
| Production Knox SSO | Not validated |
| Production cutover | Not performed |

**The exact stopping point was Stage 14.3 — preparing a consistent production intelligence snapshot from Traxon.**

The snapshot creation command was provided, but its successful execution was not confirmed in this conversation. The new production roadmap must now determine how this earlier work is reused.

## 2. Linux host and network

### Hardware and operating system

| Property | Last known value |
|---|---|
| Hostname | Dell-R660xs-189 |
| Linux account | s.vineet |
| IP address | 107.108.92.189 |
| Operating system | Ubuntu 22.04.5 LTS |
| Architecture | x86-64 |
| CPU | Dual Intel Xeon Gold 5420+ |
| Physical cores | 56 |
| Logical threads | 112 |
| Installed RAM | Approximately 251 GiB |
| Available RAM at inspection | Approximately 225 GiB |
| Filesystem | ext4 |
| Filesystem free space | Approximately 5.2 TiB |
| User storage quota | 60 GiB |
| Dedicated GPU | None observed |
| System Python | 3.10.12 |
| SQLite | 3.37.2 |
| General sudo access | Not available |

**Status:** VERIFIED/REPORTED during the 4 December infrastructure assessment; current utilization is unknown. The physical filesystem capacity must not be confused with the actual 60 GiB user quota.

### Network addresses

| Component | Address |
|---|---|
| Existing Traxon IP portal | 107.109.202.178:80 |
| Linux SSH | 107.108.92.189:22 |
| New Linux feasibility backend | 127.0.0.1:18080 |
| Historical Linux frontend proxy | Port 8080 |
| Historical personalization service | 127.0.0.1:8090 |
| Windows DEV browser through SSH tunnel | http://localhost:18080/sampark |

The Linux feasibility backend intentionally bound to loopback rather than being exposed directly to the corporate network. SSH access was through PuTTY or OpenSSH.

Previously used tunnel:

~~~bash
ssh -N -L 18080:127.0.0.1:18080 s.vineet@107.108.92.189
~~~

### Last verified network connectivity

On **9 December 2026**, the following commands successfully returned JSON from Traxon when executed on Linux:

~~~bash
curl --connect-timeout 5 --max-time 15 -sS http://107.109.202.178/briefing/meta | python3 -m json.tool
curl --connect-timeout 5 --max-time 15 -sS http://107.109.202.178/status | python3 -m json.tool
~~~

Actual metadata response:

~~~json
{
    "last_updated": "2026-12-09T11:34:45.993540",
    "filename": "briefing_2026-12-09_10-48-09.json",
    "count": 104,
    "profile": "unified"
}
~~~

Relevant scheduler status:

~~~json
{
    "is_active": false,
    "message": "Morning Briefing Complete.",
    "mode": "idle",
    "scheduler_owner": true,
    "automatic_enabled": true,
    "last_completed_at": "2026-12-09T06:04:47+00:00",
    "next_run": "2026-12-09T10:04:47+00:00",
    "duration_seconds": 2810.86,
    "stage": "complete",
    "last_error": null,
    "scheduler_interval_seconds": 14400,
    "io_workers": 3,
    "active_profile": "unified"
}
~~~

This verified **Linux-to-Windows HTTP connectivity**, not Windows-to-Linux connectivity or Sampark-to-Linux connectivity. The new worker's network reachability and the Sampark gateway remain separate verification requirements.

## 3. Actual directory layout

### Linux deployment

~~~
/data/AUTO/s.vineet/techaxis/
│
├── backend/
│   ├── main.py
│   ├── .env
│   ├── core/
│   ├── models/
│   ├── news_scrapper/
│   ├── venture_lens/
│   └── scripts/
│
├── frontend/
│   └── dist/
│       └── sampark/
│           └── index.html
│
├── model_weights/
│
├── runtime/
│   ├── news_scrapper/
│   │   ├── intelligence_store/
│   │   │   └── intelligence.db
│   │   ├── analytics.db
│   │   ├── voc.db
│   │   ├── employee_directory.db
│   │   ├── recommendation/
│   │   ├── internal_content/
│   │   ├── translation_tokenizer_cache/
│   │   └── runtime JSON/model files
│   │
│   └── venture_lens/
│
├── venv/
├── wheelhouse/
├── logs/
├── scripts/
├── backups/
└── requirements-linux-resolved.txt
~~~

**Status:** Created and deployed, according to previous engineering records. Exact current tree requires verification.

The configured model root was /data/AUTO/s.vineet/techaxis/model_weights.

The Linux runtime was intentionally separated from the backend source tree. The Linux .env was assigned permission 600. Runtime and backup directories received restricted group/other permissions during deployment.

### Missing PowerPoint asset

Expected path:

~~~
/data/AUTO/s.vineet/techaxis/backend/template.pptx
~~~

The owner subsequently identified that template.pptx was missing. Transfer from Traxon was planned but not confirmed.

### Existing historical Linux deployment

A separate older deployment existed at /data/AUTO/s.vineet/sense/.

Historical components included:

~~~
sense_frontend_proxy.py
sense_personalization_service.py
sync_unified_replica.py
run_replica_sync.sh
frontend/dist/
data/
~~~

This deployment was not removed or incorporated into the new techaxis application. Its present process state is unknown.

### Existing Windows portal

~~~
C:\App_Portable\
├── backend\
├── backend_prev\
├── frontend\
│   └── dist\
├── python_embed\
└── START_SENSE.bat
~~~

This existing IP portal was protected throughout the previous migration.

## 4. Source code and deployment provenance

### Source of truth

All ongoing application engineering used Phoenix (test/phoenix-workstation-truth-20261112). The main branch was not used.

However, the Linux feasibility deployment was initially copied from the existing Traxon portable deployment rather than built from a clean checkout of the latest Phoenix revision.

**The Linux source tree must not be assumed to match current Phoenix.** The exact Git commit represented by the original Traxon export is UNKNOWN.

### Transfer procedure

The previous Windows export used a staging directory outside the running portable application:

~~~powershell
$source = "C:\App_Portable"
$stage = "$env:USERPROFILE\TechAXis_Linux_Export_$(Get-Date -Format yyyyMMdd_HHmmss)"
~~~

Backend code, compiled frontend and model weights were staged and transferred using SCP.

Excluded material included:

~~~
runtime/
__pycache__/
.git/
.venv/
.env
.env.*
*.env
*.pyc
*.pyo
*.db
*.db-*
*.sqlite
*.sqlite-*
*.sqlite3
*.sqlite3-*
~~~

Windows embedded Python and Windows-specific virtual environments were not reused. Runtime databases were migrated separately.

### Review Queue correction

A specific Phoenix correction was committed: [d4ae723](https://github.com/stark-craft/velvet-penguin-lantern/commit/d4ae723ad3d080d68503af9024eeac1275ca4ad9).

It corrected:

- Reusing the authenticated viewer display name.
- The modal input disappearing after entering one character.
- Individual and batch review submissions.
- Backend attribution using signed viewer identity.

The owner subsequently confirmed the bug was fixed. This does not establish that every other deployed Linux file matches that commit.

## 5. Dependencies and AI models

### Python environment

The Linux virtual environment was created under /data/AUTO/s.vineet/techaxis/venv/.

Previously used initialization:

~~~bash
cd ~/techaxis
python3 -m venv venv
source venv/bin/activate
~~~

### Offline dependency strategy

Direct dependency downloads encountered corporate TLS certificate issues affecting PyPI and PyTorch downloads. The owner chose an offline dependency installation rather than modifying system certificate trust.

The Windows dependency staging location was C:\TechAXis_Linux_Deployment\wheelhouse. Linux-compatible Python 3.10 wheels were prepared on Windows and transferred to Linux.

The previous installation records include:

| Package | Reported installed version |
|---|---|
| Python | 3.10.12 |
| pip | 26.3 |
| setuptools | 84.2.1 |
| wheel | 0.48.0 |
| PyTorch CPU | 2.14.1+cpu |
| NumPy | 2.2.6 |
| pandas | 2.3.3 |
| scikit-learn | 1.6.1 |
| SciPy | 1.15.3 |
| sentence-transformers | 5.7.0 |
| transformers | 4.57.6 |
| FastAPI | 0.162.5 |
| Starlette | 1.7.0 |
| Uvicorn | 0.54.0 |

These versions come from previous engineering records and require comparison against the current pip freeze output.

Additional dependency resolution included Newspaper3k, BeautifulSoup, ReportLab, Hugging Face Xet support, CPU-compatible PyTorch and Linux-native numerical and ML dependencies.

A resolved dependency manifest was created: requirements-linux-resolved.txt.

Previous reported disk usage:

~~~
venv       ≈ 1.6 GiB
wheelhouse ≈ 349 MiB
~~~

### Local AI model inventory

The following model directories are recognized by the application code:

| Model | Consumer | Linux reuse |
|---|---|---|
| all-MiniLM-L6-v2 | Embeddings, Gatekeeper, semantic personalization | Required where semantic affinity is enabled |
| semantic_model | Preferred semantic clustering model, if present | Optional for serving-only role |
| distilbart-cnn-12-6 | Local summarization fallback | Conditional |
| distilbert-sst-2 | Sentiment classification | Conditional |
| flan-t5-local | Local opinion/insight generation | Verify completeness |
| opus-mt-tc-big-en-ko | Korean translation | Reusable |
| bouncer_model.pkl | Trained Gatekeeper classifier | Worker primarily |
| bouncer_model_broadcast.pkl | Legacy classifier checkpoint | Legacy compatibility |
| translation_tokenizer_cache | Translation tokenizer assets | Reusable after verification |

The model directory was transferred from Traxon. However, an exact per-file inventory, model hashes and independent successful load test for every model are not available in this recovery context.

**Korean translation passed the Linux application feasibility test.** This provides practical evidence for the translation pipeline, but not all other models. Docling and complete internal PDF document processing were not validated.

## 6. Startup and service management

### Previously successful startup procedure

~~~bash
cd ~/techaxis/backend
source ../venv/bin/activate
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 python -m uvicorn main:app --host 127.0.0.1 --port 18080 --workers 1 --log-level info
~~~

The application used one Uvicorn worker, loopback-only binding, local model inference, offline Hugging Face/Transformers configuration and a manually managed SSH terminal.

### Service persistence

| Capability | Status |
|---|---|
| systemd service | Not configured in this migration |
| Automatic boot startup | Not implemented |
| Persistent process supervision | Not implemented |
| Approved corporate HTTPS ingress | Not implemented |
| Sampark gateway integration | Not implemented |
| Multi-worker production serving | Not tested |
| Dedicated reverse proxy | Not configured for new application |

The owner reported that PuTTY had closed on 9 December. The Linux shell was successfully reopened, but the current Uvicorn process was not subsequently verified through a supplied listening-port result.

**Current backend process state: UNKNOWN.**

### Previous safe configuration flags

~~~dotenv
NEWSSCRAPPER_ENV=production

SENSE_MODEL_ROOT=/data/AUTO/s.vineet/techaxis/model_weights
NEWSSCRAPPER_RUNTIME_DIR=/data/AUTO/s.vineet/techaxis/runtime/news_scrapper
VENTURE_LENS_RUNTIME_DIR=/data/AUTO/s.vineet/techaxis/runtime/venture_lens
NEWSSCRAPPER_FRONTEND_DIST=/data/AUTO/s.vineet/techaxis/frontend/dist

SCHEDULER_ENABLED=false
SAMSUNG_PIPELINE_ENABLED=false
WEB_SEARCH_ENRICHMENT_ENABLED=false
FINAL_CHAT_SUMMARY_ENABLED=false
ARTICLE_IMAGE_METADATA_ENABLED=false

SENSE_OFFLINE_ONLY=true
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1

INTELLIGENCE_SQLITE_SHADOW_ENABLED=false
INTELLIGENCE_SQLITE_AUTHORITATIVE=true
UNIFIED_CORPUS_ENABLED=true

TECHSCOUT_ACTIVITY_STORE_ENABLED=true
TECHAXIS_DIRECTORY_ENABLED=true

FOR_YOU_ENABLED=true
FOR_YOU_DEFAULT_LANDING=true
FOR_YOU_HOOKS_ENABLED=true
FOR_YOU_SEMANTIC_AFFINITY_ENABLED=true

WEB_CONCURRENCY=1
UVICORN_WORKERS=1

NEWSSCRAPPER_USE_SYSTEM_CA=true
TECHAXIS_APPLICATION_ONLY=true
~~~

This is a historical safe-flag inventory, not the complete .env. No credentials or signing secrets are reproduced.

### Application-only isolation

An important Linux-specific modification was made to news_scrapper/application.py.

Personal URL briefing job recovery was guarded:

~~~python
if not env_bool("TECHAXIS_APPLICATION_ONLY", False):
    resume_personal_briefing_jobs()
~~~

Scheduler ownership was prevented:

~~~python
owns_runtime = (
    False if env_bool("TECHAXIS_APPLICATION_ONLY", False)
    else scheduler_owner.acquire()
)
~~~

A second modification in main.py introduced an application-only middleware guard. When enabled, it blocked engine operations including:

~~~
/crawl
POST /scheduler/run
POST /train
POST /gatekeeper/retry
POST /gatekeeper/restore
POST /not-interested
POST /not-interested/restore
POST /briefing/remove
POST /briefing/restore
POST /viewer/briefings
POST /viewer/briefings/{job_id}/retry
~~~

The owner reported completing these modifications. The purpose was to prevent the Linux application from accidentally becoming another scheduler or training engine.

These changes were Linux-local modifications and must not be silently overwritten by a newer source release without equivalent role enforcement.

**Important:** Application-only isolation did not prove that every outbound network operation was disabled. Research refresh, report AI and remote image retrieval still require separate handling.

## 7. Runtime and storage migration

### Actual Linux database origin

The owner chose to use temporary DEV database snapshots for feasibility testing.

The DEV source was C:\scrappyV3\news_scrapper\runtime\.

The staging directories were created under C:\TechAXis_Linux_Deployment\.

SQLite online backup was used to create consistent snapshots before transferring them.

| Database | Origin | Production reuse |
|---|---|---|
| intelligence_store/intelligence.db | DEV | Replace with canonical production corpus |
| analytics.db | DEV | Do not migrate employee activity into new production |
| voc.db | DEV | Do not reuse automatically |
| employee_directory.db | DEV | Verify approved directory source |

Previous engineering records indicate that all four databases passed integrity checks. The exact DEV database counts are not recoverable from the currently accessible command transcripts.

### Runtime files copied

The reported Linux runtime footprint was approximately 366 MB.

| File or directory | Reported size |
|---|---:|
| analytics.db | 1.1 MB |
| voc.db | 60 KB |
| employee_directory.db | 24 KB |
| bouncer_model.pkl | 3.8 KB |
| bouncer_model_broadcast.pkl | 3.8 KB |
| training_dataset.csv | 142 MB |
| trainingData.json | 1.1 MB |
| trainingData_broadcast.json | 28 KB |
| seen_registry.json | 1.8 MB |
| dropped_articles.json | 2.8 MB |
| gatekeeper_restore_queue.json | 3.1 KB |
| viewer_personalization.json | 113 KB |
| viewer_saved_store.json | 83 KB |
| viewer_url_briefings.json | 37 KB |
| viewer_profiles.json | 8.5 KB |
| viewer_hidden_store.json | 6 KB |
| viewer_identity_claims.json | 1.4 KB |
| workflow_store.json | 12 KB |
| recommendation/ | Present |
| internal_content/ | Present |
| translation_tokenizer_cache/ | Present |

These are historical recorded file sizes, not current measurements.

### Data isolation requirements

Under the new Knox production architecture, the following historical stores must not automatically become production user state:

~~~
analytics.db
voc.db
viewer_profiles.json
viewer_identity_claims.json
viewer_personalization.json
viewer_saved_store.json
viewer_hidden_store.json
viewer_url_briefings.json
recommendation/
workflow_store.json
private_reports.json
~~~

Internal content and Research watchlists or user-specific preferences also require explicit ownership and migration decisions.

The shared intelligence corpus is a separate data domain and may be migrated from the approved canonical production source while preserving stable article/share identities.

### Last directly verified Traxon database state

On **9 December 2026**, actual output from the existing production Traxon database was:

~~~
Database exists: True
Size (MB): 171.11
Integrity: ok

briefings: 190
articles: 5386
article_versions: 16942
briefing_articles: 24811
~~~

Latest five editions:

~~~
briefing_2026-12-09_10-48-09.json    162
briefing_2026-12-09_05-46-07.json    153
briefing_2026-12-09_00-15-24.json    140
briefing_2026-12-08_19-01-19.json    186
briefing_2026-12-08_14-18-14.json    149
~~~

This is the last verified production intelligence state **from this migration conversation**, not necessarily the latest available worker snapshot.

### Critical synchronization discovery

| Data source | Latest briefing article count |
|---|---:|
| Authoritative SQLite database | 162 |
| /briefing/meta endpoint | 104 |

Code inspection established that the existing briefing API applies content filtering, and /latest-briefing additionally performs viewer-dependent filtering and ranking.

These endpoints must not be treated as authoritative full-corpus replication interfaces.

The new worker-to-Linux publication mechanism must preserve complete editions, stable article identities, stable share IDs, article versions, publication timestamps, membership and ordering, and retention policy.

## 8. Functional feasibility test matrix

The following reflects the previous owner-reported Linux functional testing, primarily during the early December migration. Exact timestamps for individual UI actions are unavailable.

| Feature | Result | Evidence or limitation |
|---|---|---|
| Linux frontend | PASS | Owner accessed application through SSH tunnel |
| All News | PASS | Core application feasibility |
| For You | PASS | Owner-tested |
| Personalization | PASS | Owner-tested |
| Like/dislike | PASS | Owner-tested |
| Clear reaction | PASS | Owner-tested |
| Follow/unfollow | PASS | Owner-tested |
| Saved & Following | PASS | Follow mechanism reused; no distinct Save for Later feature verified |
| Not Interested / hide | PASS | Local viewer operation |
| Analytics tracking | PASS | Owner-tested |
| VOC submission | PASS | Owner-tested |
| VOC review/resolution | PASS | Owner-tested |
| Historical search | PASS | Owner-tested |
| Samsung Global News | PASS | Owner-tested |
| Samsung Local News | PASS | Owner-tested |
| World Explorer | PASS | Owner-tested |
| Korean translation | PASS | Owner-tested |
| Article sharing | PASS | Owner-tested |
| Review Queue | PASS after correction | Viewer name bug fixed |
| Draft Word export | PASS | Owner-tested |
| Draft Excel export | PASS | Owner-tested |
| Draft PowerPoint export | FAIL | Missing template.pptx identified |
| Create Report | PARTIAL / FAIL | Editor accessible; AI configuration missing |
| Research cached data | PASS | Owner-tested |
| Research live refresh | FAIL | External integration unavailable |
| Jira creation | FAIL | Jira not configured |
| Internal document upload | NOT TESTED | Native document-processing stack unverified |
| Linux Samsung Chat execution | NOT VALIDATED | Disabled/not configured |
| Linux Samsung Web Search execution | NOT VALIDATED | Disabled/not configured |
| Gatekeeper training on Linux | Intentionally disabled | Role isolation |
| Manual URL generation | NOT TESTED / restricted | Engine-dependent route |
| Linux → Traxon /briefing/meta | PASS | Actual output, 9 December |
| Linux → Traxon /status | PASS | Actual output, 9 December |
| Knox production SSO | NOT TESTED | Previous deployment used legacy identity |
| 2,000 concurrent users | NOT TESTED | BOE sizing only |

The failures related to Chat, Jira and Research were primarily identified as missing integration configuration. Successful future delegation cannot be assumed until tested.

## 9. Previous plan versus actual execution

### Original architecture

~~~mermaid
flowchart TB
    U["Employee browser / legacy identity / temporary access"]
    L["Linux application server<br/>Frontend + backend + temporary DEV state"]
    T["Existing Traxon portal<br/>Production scheduler + intelligence + enterprise APIs"]
    U --> L
    L -. "Planned synchronization and delegation" .-> T
    T -. "Proposed intelligence transfer" .-> L
~~~

The previous plan was to use the existing Traxon deployment as the intelligence source while Linux became the user-facing application plane. The owner explicitly required the existing Traxon application to remain undisturbed.

### Completed engineering sequence

| Stage | Work | Status |
|---|---|---|
| 1 | Linux host assessment | Complete |
| 2 | Directory creation and Python venv | Complete |
| 3 | Offline wheel preparation | Complete |
| 4 | Linux dependency installation | Complete |
| 5 | Backend source transfer | Complete |
| 6 | Frontend build transfer | Complete |
| 7 | Model assets transfer | Complete |
| 8 | Linux environment configuration | Complete |
| 9 | Scheduler/trainer isolation | Complete, reported |
| 9B | Application-only API guard | Complete, reported |
| 10 | Independent application keys and temporary identity compatibility | Complete, reported |
| 11 | DEV SQLite snapshots | Complete |
| 12 | DEV runtime asset migration | Complete |
| 13 | Linux startup and feasibility | Complete |
| 14.1 | Traxon production DB inspection | Complete |
| 14.2 | Linux-to-Traxon HTTP connectivity | Complete |
| 14.3 | Production baseline preparation | Stopped here |
| 14.4 | Incremental synchronization engine | Not started |
| 14.5 | Automatic polling and recovery | Not started |
| 14.6 | Live synchronization test | Not started |
| 14.7 | Outage and recovery test | Not started |

The old implementation should be treated as a **successful technical feasibility deployment**, not as the intended production release.

## 10. Reuse assessment for the new architecture

The new target separates the legacy IP portal from the new worker and Knox application deployment.

The recovery prompt describes the new Windows worker as proposed. However, newer engineering context from 10 December reports that an isolated worker has subsequently been prepared and its corpus validated. That newer checkpoint belongs to the main engineering conversation and supersedes the proposed-worker status in the recovery prompt.

### Reuse matrix

| Component | Decision | Reason |
|---|---|---|
| Linux hardware | Reuse | Capacity and OS suitability established |
| SSH connectivity | Reuse | Previously working |
| Linux deployment knowledge | Reuse | Application successfully launched |
| Offline wheelhouse | Verify and reuse | Avoid repeating corporate TLS dependency problems |
| Python venv | Verify compatibility | Existing dependencies may satisfy new Phoenix release |
| Dependency manifest | Reuse | Useful reproducible baseline |
| Local model weights | Verify and reuse | Avoid downloading large assets again |
| Translation assets | Reuse after validation | Functional feasibility passed |
| Old backend source | Replace through controlled isolated release | Source revision and identity mode outdated |
| Old compiled frontend | Preserve for testing; not target production frontend | Sampark integration supersedes standalone deployment |
| DEV intelligence database | Preserve as test backup | Not canonical production corpus |
| DEV analytics database | Isolate | Contains temporary legacy identity state |
| DEV personalization | Isolate | Must not contaminate Knox production identities |
| DEV VOC state | Isolate | Requires separate migration decision |
| Employee directory | Verify | Approved source and Knox mapping required |
| Application-only isolation | Preserve behavior | Prevent duplicate scheduler and engine operations |
| Old IP-based access rules | Replace for production | Knox authentication and role validation required |
| Existing identity secrets | Do not automatically reuse | New production identity boundary |
| Old Traxon scheduler | Protect | Independent legacy portal must remain operational |
| New Windows worker | Follow current master roadmap | Different role and lifecycle |
| Old synchronization design | Reassess | New worker is the intended source |
| Research cache | Verify and separate personal state | Shared data and user state differ |
| PowerPoint template | Transfer verified asset | Identified missing dependency |
| Docling/PDF processing | Validate | Untested |
| Linux production ingress | Implement | Existing loopback setup only |
| Persistent process supervision | Implement | Manual Uvicorn startup not production-ready |

### Recommended preservation boundary

Do not delete the previous Linux deployment. Its source, virtual environment, model assets and test runtime provide a useful reference environment.

A controlled new release with isolated production state is preferable to overwriting the old application in place before verifying dependencies and identity behavior.

No new release directory or destructive reset was performed in this recovery exercise.

## 11. Minimal next read-only verification checklist

**The following commands are suggestions only. None were executed as part of this recovery report.**

### 11.1 Verify host and capacity

~~~bash
hostname
whoami
uname -m
cat /etc/os-release
lscpu
free -h
df -h "$HOME"
quota -s
~~~

Expected interpretation: confirm that this remains the same Linux host and inspect actual available resources and quota.

### 11.2 Verify existing deployment

~~~bash
ls -ld ~/techaxis ~/techaxis/backend ~/techaxis/venv ~/techaxis/model_weights ~/techaxis/runtime ~/techaxis/backups
du -sh ~/techaxis/venv ~/techaxis/wheelhouse ~/techaxis/model_weights ~/techaxis/runtime ~/techaxis/backups
ls -lh ~/techaxis/backend/template.pptx
~~~

Expected interpretation: determine which previously prepared components remain available.

### 11.3 Verify processes and listening ports

~~~bash
ss -ltnp | grep -E ':18080|:8080|:8090'
ps -u "$(whoami)" -o pid,comm
~~~

Expected interpretation: distinguish the previous feasibility backend and historical services without exposing complete process arguments or credentials.

### 11.4 Verify Python environment

~~~bash
~/techaxis/venv/bin/python --version
~/techaxis/venv/bin/python -m pip show torch transformers sentence-transformers fastapi uvicorn scikit-learn
~/techaxis/venv/bin/python -m pip check
~~~

Expected interpretation: establish whether the existing Linux environment can support the new Phoenix code.

### 11.5 Verify model directory inventory

~~~bash
find ~/techaxis/model_weights -mindepth 1 -maxdepth 1 -type d -printf '%f\n'
du -sh ~/techaxis/model_weights/* 2>/dev/null
~~~

Expected interpretation: identify the actual available model directories and disk footprint, without loading or downloading models.

### 11.6 Verify safe configuration flags

~~~bash
grep -E '^(TECHAXIS_IDENTITY_MODE|TECHAXIS_APPLICATION_ONLY|SCHEDULER_ENABLED|SAMSUNG_PIPELINE_ENABLED|WEB_SEARCH_ENRICHMENT_ENABLED|FINAL_CHAT_SUMMARY_ENABLED|INTELLIGENCE_SQLITE_AUTHORITATIVE|INTELLIGENCE_SQLITE_SHADOW_ENABLED|UNIFIED_CORPUS_ENABLED|SENSE_OFFLINE_ONLY|HF_HUB_OFFLINE|TRANSFORMERS_OFFLINE)=' ~/techaxis/backend/.env
~~~

Only explicitly selected non-secret flags should be printed. Do not print the complete environment file.

### 11.7 Verify Linux-local database integrity

~~~bash
~/techaxis/venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path

p = Path.home() / "techaxis/runtime/news_scrapper/intelligence_store/intelligence.db"

print("Exists:", p.is_file())

if p.is_file():
    with sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        print("Integrity:", db.execute("PRAGMA quick_check").fetchone()[0])
        print("Briefings:", db.execute("SELECT COUNT(*) FROM briefings").fetchone()[0])
        print("Latest:", db.execute(
            "SELECT filename, article_count FROM briefings ORDER BY mtime_ns DESC LIMIT 1"
        ).fetchone())
PY
~~~

This reports aggregate metadata, not private employee records.

### 11.8 Decisions requiring approval or confirmation

Before implementing the new production deployment, establish:

- Actual Sampark gateway and API routing arrangement.
- Verified Knox identity assertion/session contract.
- Approved Linux bind address and ingress port.
- Worker-to-Linux publication transport.
- Whether Linux pulls committed data or receives an approved publication artifact.
- Production user-state initialization policy.
- Scheduler ownership during migration and after cutover.
- Persistent service management within available Linux permissions.
- Corporate API quota ownership and remote-operation authorization.
- Backup retention and rollback procedure.

No old IP-based authorization should silently become the production Knox authorization mechanism.

## 12. Handoff block

~~~yaml
project: Samsung TechAXis

repository: stark-craft/velvet-penguin-lantern
branch: test/phoenix-workstation-truth-20261112

previous_linux_migration:
  status: feasibility_successful
  production_cutover: false
  identity: legacy
  data_origin: DEV
  exact_deployed_git_revision: UNKNOWN

linux:
  hostname: Dell-R660xs-189
  ip: 107.108.92.189
  account: s.vineet
  os: Ubuntu 22.04.5
  architecture: x86_64
  physical_cores: 56
  logical_threads: 112
  installed_ram_gib: 251
  user_storage_quota_gib: 60
  gpu: none_observed

paths:
  root: /data/AUTO/s.vineet/techaxis
  backend: /data/AUTO/s.vineet/techaxis/backend
  frontend: /data/AUTO/s.vineet/techaxis/frontend/dist
  venv: /data/AUTO/s.vineet/techaxis/venv
  wheelhouse: /data/AUTO/s.vineet/techaxis/wheelhouse
  models: /data/AUTO/s.vineet/techaxis/model_weights
  runtime: /data/AUTO/s.vineet/techaxis/runtime
  backups: /data/AUTO/s.vineet/techaxis/backups

previous_runtime:
  python: 3.10.12
  bind_host: 127.0.0.1
  bind_port: 18080
  uvicorn_workers: 1
  process_management: manual
  currently_running: UNKNOWN
  scheduler_enabled: false
  application_only: true
  sqlite_authoritative: true
  offline_models: true

legacy_windows_portal:
  root: C:\App_Portable
  ip: 107.109.202.178
  modification_allowed: false

last_verified_old_production_corpus:
  date: 2026-12-09
  integrity: ok
  briefings: 190
  articles: 5386
  article_versions: 16942
  occurrences: 24811
  latest: briefing_2026-12-09_10-48-09.json
  latest_articles: 162
  metadata_api_articles: 104

last_verified_network:
  date: 2026-12-09
  linux_to_legacy_windows: PASS
  briefing_meta: PASS
  scheduler_status: PASS

previous_checkpoint:
  stage: 14.3
  description: Production intelligence snapshot preparation
  snapshot_installed_on_linux: false
  incremental_sync_implemented: false
  remote_relay_implemented: false

reusable:
  - Linux infrastructure
  - Offline dependency wheelhouse
  - Python environment subject to verification
  - Local model assets subject to verification
  - Application-only isolation engineering
  - Linux startup knowledge
  - Functional feasibility results

must_isolate_or_replace:
  - DEV employee activity
  - DEV personalization
  - Legacy viewer identity
  - Legacy production access assumptions
  - Outdated backend release
  - Temporary frontend serving arrangement

pending:
  - New Phoenix release compatibility
  - Knox production identity verification
  - Sampark frontend integration
  - Worker publication contract
  - Isolated production runtime
  - PowerPoint template
  - Document processing validation
  - Research and Jira delegation
  - Persistent Linux service
  - Production ingress
  - 2000-user load acceptance
~~~

## Recovery conclusion

**We do not need to start the Linux migration from scratch.**

The most time-consuming infrastructure work — offline dependency resolution, Python environment preparation, model transfer, application startup and functional feasibility testing — was already substantially completed.

The main work now is to reconcile that successful feasibility environment with the new worker-based, Knox-authenticated production architecture.

The previous Stage 14 synchronization plan should not be resumed automatically. The current master roadmap and its latest verified worker checkpoint take precedence.

No deployment changes, host commands or database mutations were performed during the recovery exercise. This Markdown file archives that report; it does not establish any new host verification. Where exact historical command outputs were unavailable, reported completion is distinguished from verified evidence.
