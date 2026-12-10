# TechAXis production migration — live engineering checkpoint

Updated: 2026-12-10 IST. Owner: Vineet Singh.
Branch: `test/phoenix-workstation-truth-20261112` (Phoenix), repository `stark-craft/velvet-penguin-lantern`.
**Current checkpoint: Stage 1, Phase 1.1, Windows traction PC inventory — Steps 1–4 inventory complete; Step 5 initial isolated asset copy commands issued, execution pending. No host changes confirmed yet.**

## Start here in a replacement ChatGPT conversation

Read this file on the current Phoenix branch first, then [production migration roadmap](TECHAXIS_PRODUCTION_MIGRATION_ROADMAP.md), [Linux recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md), and [Knox SSO contract](TECHAXIS_KNOX_SSO_INTEGRATION.md). The roadmap is a plan; this file records execution. Read existing evidence before asking for new commands. Do not restart at Step 1. Continue one small verified step at a time; wait for owner to paste actual terminal output before treating a step as complete. Do not deploy or modify code without explicit owner approval. Keep this checkpoint updated after each material milestone, including commands, results, decisions, blockers and exact next step. Never put credentials or employee records into this file.

Application baseline before documentation commits: `a09768fdbe49fa1042eb4f7581760b81c2f44f8e` (latest For You redesign, Knox, Research visibility changes). Roadmap commit: `c9c96858309267bbe8a99b69efcdf45ccfc4abf1`. Owner's dev source is `C:\scrappyV3`; local sync/test status of every recent application change must be confirmed if needed. No assumption that host is on latest Phoenix.

## Agreed target architecture / non-negotiables

- Existing IP-based portal on Windows traction PC, `C:\App_Portable`, remains live and untouched during preparation. It is the current generation source. No independent second production scheduler or duplicate Samsung API consumption.
- New independent Windows scheduler worker proposed at `C:\TechAXis_Worker`, retaining backend package layout and compatible copies of Python and required models, no worker frontend. New directory did not exist at Step 4; Step 5 copy commands issued, execution not confirmed. Dedicated START_SCHEDULER.bat and explicit role controls still need implementation.
- Linux owns employee-serving APIs, Knox identity, new employee runtime stores and local replica of committed shared intelligence. Linux generation/training disabled or explicitly delegated, not merely SCHEDULER_ENABLED=false. Do not wipe previous Linux migration; recover its exact state first. Linux recovery report still pending.
- Sampark hosts news-ui and authenticates users; API gateway routes exclusively to Linux, never directly to Windows. Current frontend uses relative APIs; Vite's localhost proxy is development only. Signed SSO or agreed verified alternative required. Browser Knox ID is a hint, not authentication.
- Copy only permitted shared intelligence and stable article/share identity metadata, not old IP/DEV personal stores. Never copy live SQLite/WAL files as an ordinary folder copy; use consistent backup/export. Do not copy real .env to GitHub or expose secrets in chat.
- Keep current scheduler running during read-only inventory. No changes to live START_SENSE.bat, ports, env, runtime, models or services. No new worker launch until role/dependency/single-owner safeguards are verified.

## Stage 1 checklist

| Step | Status | Evidence |
| --- | --- | --- |
| Roadmap and recovery prompt committed | COMPLETE | c9c9685 |
| Step 1: App_Portable tree | COMPLETE | Owner pasted PowerShell output |
| Step 2: startup script | COMPLETE | Owner pasted Get-Content output |
| Step 2: model directory listing | COMPLETE | Five local weight folders; models/hub exists |
| Step 2: disk/Python/SQLite | COMPLETE | 88.31 GB free; Python 3.11.9; SQLite 3.45.1 |
| Step 3: sizes, runtime names, hub cache, safe env flags | COMPLETE | Owner pasted all four PowerShell outputs |
| Step 4: final dependency, corpus and destination preflight | COMPLETE | Owner provided all four outputs; DB health not yet checked |
| Step 5: create independent worker and copy immutable assets | PENDING | Commands issued below; owner execution/verification pending |
| Implement/test scheduler-only role and startup | NOT STARTED | Engineering required |
| Linux recovery and application migration | NOT STARTED in this migration | Prior separate conversation may have completed reusable work |
| Publication/sync, Sampark handoff, acceptance | NOT STARTED | See roadmap |

## Verified evidence — traction PC, 2026-12-10

PowerShell prompt originally `PS C:\Users\tech.connect>`, then `PS C:\App_Portable>`. Actual directory names from Get-ChildItem (read-only):

```text
C:\App_Portable\
  backend\                         last modified 2026-12-04 10:17:17
    .docling-venv\
    core\
    docling-wheelhouse\
    models\
      hub\
    model_weights\
      all-MiniLM-L6-v2\
      distilbart-cnn-12-6\
      distilbert-sst-2\
      flan-t5-local\
      opus-mt-tc-big-en-ko\
      .gitkeep
    news_scrapper\
    scripts\
    venture_lens\
    _pycache_\                    as displayed in owner output
    .env
    .previous.env
    docling-requirements-traction.txt
    main.py
    template.pptx
  backend_prev\
  frontend\
  python_embed\
    Lib\
    Scripts\
    python.exe
    python311.dll
    python311.zip
    python311._pth
    sqlite3.dll
    other embedded Python DLL/PYD files
  START_SENSE.bat
```

Root listings show backend_prev, frontend and START_SENSE.bat last modified Dec 4, 2026; python_embed last modified Aug 12, 2026. Directory timestamps do not prove source version or installed dependency versions.

### Existing START_SENSE.bat facts (inspected, not modified)

- ROOT_DIR=%~dp0; BACKEND_DIR=%ROOT_DIR%backend; FRONTEND_DIR=%ROOT_DIR%frontend\dist; PYTHON_EXE=%ROOT_DIR%python_embed\python.exe.
- RUNTIME_DIR=%BACKEND_DIR%\news_scrapper\runtime; UNIFIED_HISTORY=%RUNTIME_DIR%\intelligence_store\unified\history.
- SERVER_IP=107.109.202.178; SERVER_PORT=80; LOCAL_STATUS_URL=http://127.0.0.1/status; APP_URL=http://%SERVER_IP%/sampark. These are values in the Windows batch file, not a verified Linux address or network assignment.
- PYTHONUNBUFFERED=1, PYTHONUTF8=1; validates Python, main.py, .env and frontend/dist/index.html.
- Shows latest legacy unified history JSON filename if present. This is not proof of latest SQLite-authoritative briefing.
- Changes cwd to backend; executes `start /B "" "%PYTHON_EXE%" -m uvicorn main:app --host 0.0.0.0 --port %SERVER_PORT% --workers 1 --log-level info`.
- Polls local /status for HTTP 200 (up to 90 iterations); opens Sampark URL in browser; pauses to keep terminal open.
- New worker launcher must NOT copy port 80, browser opening or frontend requirement. Proposed role-specific preflight and private/loopback control only after design.

### Python/disk/model evidence

`& C:\App_Portable\python_embed\python.exe -B --version` returned **Python 3.11.9**.
`& C:\App_Portable\python_embed\python.exe -B -c "import sqlite3; print(sqlite3.sqlite_version)"` returned **3.45.1**.
`Get-PSDrive -Name C`: UsedGB=111.69, FreeGB=88.31 (PowerShell /1GB units). Step 3 measured Python plus model_weights at 3.30 GB (PowerShell GiB units); 85.01 GB nominal free after these copies, excluding backend, growth and backup space.

MiniLM is used by embeddings/Gatekeeper/clustering; BART is local summarization fallback; distilbert sentiment and FLAN-T5 may be needed by existing backend paths; Korean model serves translation. Keep all five weight directories initially if size/compatibility allows, then determine exact required model assets from code and preflight. Step 3 confirms `models/hub` is Docling-specific; exclude it, separate Docling venv and wheelhouse provisionally, subject to actual imports and worker validation. Do not copy old active runtime wholesale.

## Step 3 verified evidence — 2026-12-10

All four requested PowerShell outputs received. No copy, launch or host modification yet.

### Measured sizes (PowerShell /1GB, rounded)

| Source | Size GB |
| --- | ---: |
| C:\App_Portable\python_embed | 1.43 |
| C:\App_Portable\backend\model_weights | 1.87 |
| C:\App_Portable\backend\models | 0.49 |
| C:\App_Portable\backend\.docling-venv | 1.39 |
| C:\App_Portable\backend\news_scrapper\runtime | 0.42 |

Initial immutable assets total 3.30 GB; 85.01 GB nominal free afterwards, before code/runtime/backups. `models/hub` contains `.locks`, `models--docling-project--docling-layout-heron`, `models--docling-project--docling-models`, `CACHEDIR.TAG`. Exclude Docling cache, venv, wheelhouse provisionally, subject to import validation. Keep all five local model_weights folders initially.

### Runtime inventory (names and sizes only, no records)

Directories: history_archive, intelligence_store, internal_content, recommendation, samsung_pipeline_cache, translation_tokenizer_cache.

Scheduler/training candidates (not authorized for live copying): bouncer_model.pkl (3804 B), bouncer_model_broadcast.pkl (3804 B), dropped_articles.json (3013095 B), gatekeeper_restore_queue.json (6251 B), scheduler_state.json (924 B), seen_registry.json (1879906 B), trainingData.json (1101444 B), trainingData_broadcast.json (28616 B), training_dataset.csv (136212547 B), unified_migration_report.json (631 B), relevant backups and samsung_pipeline_cache. These may include legacy feedback or ongoing work; determine required scope and consistency at approved checkpoint, not blanket transfer. Region learning, not_interested, workflow, internal_content, history_archive require separate shared/private classification and approval. Do not copy active scheduler_owner.lock, .oslock or .stale-backup.

Private/legacy records to exclude from new worker or fresh Knox employee state: access_control.json and audit (and backups), analytics.db (2105344 B), employee_directory.db (24576 B), jira_news_issues.sqlite3 (12288 B), private_reports.json and backup, recommendation/, usage_tracker.json (8685959 B), viewer_hidden_store.json, viewer_identity_claims.json and backup, viewer_personalization.json and backup, viewer_profiles.json, viewer_saved_store.json and backup, viewer_url_briefings.json and backup, voc.db (61440 B), voc_feedback.json (2021 B). No record contents inspected. Preserve original stores unchanged. Business-owned data or directory may require approved targeted migration, not automatic reset or copy.

### Safe .env allowlist actually returned

```dotenv
NEWSSCRAPPER_ENV=production
INTELLIGENCE_SQLITE_SHADOW_ENABLED=false
INTELLIGENCE_SQLITE_AUTHORITATIVE=true
SCHEDULER_ENABLED=true
UNIFIED_CORPUS_ENABLED=true
SENSE_MODEL_ROOT=C:\App_Portable\backend\model_weights
NEWSSCRAPPER_RUNTIME_DIR=C:\App_Portable\backend\news_scrapper\runtime
VENTURE_LENS_RUNTIME_DIR=C:\App_Portable\backend\venture_lens\runtime
KOREAN_TRANSLATION_MODEL_PATH=C:\App_Portable\backend\model_weights\opus-mt-tc-big-en-ko
```

SCHEDULER_INTERVAL_SECONDS, HF_HOME, HF_HUB_OFFLINE, TRANSFORMERS_OFFLINE were not returned by this allowlist; actual effective settings remain unknown. Do not infer absent env from missing line alone. Config establishes SQLite-authoritative intent, not actual database health. Never rebuild from frozen JSON after activation. Seed via consistent SQLite backup/export preserving share IDs. Live Windows portal remains source; no new scheduler starts until approved cutover.

## Step 4 verified evidence — 2026-12-10

Owner supplied complete pre-copy read-only outputs. No worker files created yet.

- python311._pth exact lines: python311.zip, ., Lib/site-packages, import site, ..\backend. All explicit paths relative. Original sys.executable = C:\App_Portable\python_embed\python.exe; sys.path resolved only to C:\App_Portable\python_embed\python311.zip, C:\App_Portable\python_embed, C:\App_Portable\python_embed\Lib\site-packages, C:\App_Portable\backend.
- importlib.util.find_spec found all 10 checked modules: uvicorn, fastapi, dotenv, scrapy, torch, transformers, sentence_transformers, sklearn, numpy, requests. Discovery, not actual runtime imports or dependency compatibility.
- intelligence_store directory contains broadcast, default, pending, unified, intelligence.db (182157312 bytes = 173.72 MiB; last modified Dec 10 08:12:29 AM as displayed). Database presence and live metadata verified, not integrity/activation/share ID audit. Do not copy live DB or pending folder.
- Test-Path C:\TechAXis_Worker returned False.
- GET http://127.0.0.1/status returned is_active=False, mode=idle, scheduler_owner=True, automatic_enabled=True, run_queued=False, last_completed_at=2026-12-10T02:42:29+00:00 (08:12:29 IST), next_run=2026-12-10T06:42:29+00:00 (12:12:29 IST). This is a snapshot, not a guarantee scheduler remains idle.
- GET http://127.0.0.1/briefing/meta returned filename=briefing_2026-12-10_07-19-03.json, count=109, profile=unified, last_updated=2026-12-10T08:12:29.479343 (timezone not included; displayed as server-local timestamp). Existing portal responding.

## EXACT NEXT STEP — Step 5 initial isolated asset copy

Owner is to run these commands in PowerShell on Windows traction PC only. New destination must not exist at start. Copy only python_embed and model_weights. Create empty backend, logs and publication directories; no runtime files, env, backend code, Docling, frontend, scheduler ownership files or production DB. Do not launch a backend. No changes to source deployment. Robocopy uses no /MIR, /PURGE, /MOVE or /MOV. /XJ excludes junctions. File count and total bytes are a basic copy check, not a cryptographic manifest. If any step fails, stop and report output; do not rerun over partially created destination without reviewing it.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $src = 'C:\App_Portable'
    $dst = 'C:\TechAXis_Worker'

    if (Test-Path -LiteralPath $dst) {
        throw "Destination already exists. Stop and inspect it."
    }

    foreach ($rel in @('python_embed','backend\model_weights')) {
        if (-not (Test-Path -LiteralPath (Join-Path $src $rel) -PathType Container)) {
            throw "Source directory missing: $rel"
        }
    }

    New-Item -ItemType Directory -Path $dst | Out-Null
    foreach ($rel in @('backend','logs','publication')) {
        New-Item -ItemType Directory -Path (Join-Path $dst $rel) | Out-Null
    }

    foreach ($rel in @('python_embed','backend\model_weights')) {
        $from = Join-Path $src $rel
        $to = Join-Path $dst $rel

        robocopy $from $to /E /COPY:DAT /DCOPY:DAT /R:1 /W:2 /XJ /NP /NFL /NDL
        $rc = $LASTEXITCODE
        if ($rc -ge 8) { throw "Robocopy failed for $rel (exit $rc)" }

        $a = Get-ChildItem -LiteralPath $from -Recurse -File -Force |
            Measure-Object Length -Sum
        $b = Get-ChildItem -LiteralPath $to -Recurse -File -Force |
            Measure-Object Length -Sum

        [PSCustomObject]@{
            Component = $rel
            SourceFiles = $a.Count
            CopiedFiles = $b.Count
            SourceBytes = $a.Sum
            CopiedBytes = $b.Sum
            Match = ($a.Count -eq $b.Count -and $a.Sum -eq $b.Sum)
            RobocopyExit = $rc
        } | Format-List

        if ($a.Count -ne $b.Count -or $a.Sum -ne $b.Sum) {
            throw "Copy verification mismatch for $rel. Stop."
        }
    }

    $py = Join-Path $dst 'python_embed\python.exe'
    & $py -B --version
    if ($LASTEXITCODE -ne 0) { throw "Copied Python failed." }

    & $py -B -c "import sys, sqlite3, importlib.util; print('Python:',sys.executable); print('SQLite:',sqlite3.sqlite_version); print('Paths:',sys.path); names=['uvicorn','fastapi','dotenv','scrapy','torch','transformers','sentence_transformers','sklearn','numpy','requests']; print({n:importlib.util.find_spec(n) is not None for n in names}); assert not any('app_portable' in p.lower() for p in sys.path), 'Old deployment path detected'; assert all(importlib.util.find_spec(n) is not None for n in names), 'Missing package'"
    if ($LASTEXITCODE -ne 0) { throw "Copied Python validation failed." }

    Get-ChildItem -LiteralPath $dst -Force | Select-Object Mode, Name
    Get-ChildItem -LiteralPath "$dst\backend" -Force | Select-Object Mode, Name

    Invoke-RestMethod -Uri 'http://127.0.0.1/status' -TimeoutSec 10 |
        Select-Object is_active, mode, scheduler_owner, automatic_enabled, run_queued
}
```

Expected: matching file counts/byte totals, Python 3.11.9, SQLite 3.45.1, paths scoped to C:\TechAXis_Worker, all modules discoverable, original portal still responds (scheduler may be active by then; do not interfere). Source may be scanned while live because only installed dependencies/model weights are copied; avoid concurrent dependency/model upgrades. No runtime DB copied. After owner supplies output, review and update checkpoint. Next plan pinned Phoenix backend transfer (code-only allowlist and source revision), dedicated worker role/startup, separate env with safe paths, consistent scheduler seed/corpus and publication. No production scheduler launch until ownership transfer and sync are ready.

## Linux evidence and follow-up

The Linux machine has been used for previous feasibility migration in another conversation. No new Linux commands have been executed in this roadmap session. Actual host/IP/service/runtime paths must be recovered, not inferred from START_SENSE.bat. Owner will paste [the recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md) into the old chat and bring back its report. Preserve prior work and reconcile it with Knox target before Linux modifications.

## Change log

- 2026-12-10: roadmap and recovery prompt committed to Phoenix; no application changes.
- 2026-12-10: traction inventory Steps 1 and 2 completed from owner-provided outputs; Step 3 requested. This checkpoint created before Step 3 results. No operational changes.

- 2026-12-10: Step 3 complete; sizes, Docling cache, runtime inventory and safe env flags recorded. Step 4 read-only preflight requested. No operational changes.

- 2026-12-10: Step 4 completed. Relative Python paths, ten discoverable packages, absent worker destination, 182157312-byte intelligence.db and live scheduler/briefing metadata verified. Step 5 isolated asset copy commands issued; execution pending. No host changes confirmed.
