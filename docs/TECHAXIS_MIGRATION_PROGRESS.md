# TechAXis production migration — live engineering checkpoint

Updated: 2026-12-10 IST. Owner: Vineet Singh.
Branch: `test/phoenix-workstation-truth-20261112` (Phoenix), repository `stark-craft/velvet-penguin-lantern`.
**Current checkpoint: Stage 1, Phase 1.1, Windows traction PC inventory — Step 3 outputs pending. Documentation/read-only inspection only. No host changes have been made in this migration.**

## Start here in a replacement ChatGPT conversation

Read this file on the current Phoenix branch first, then [production migration roadmap](TECHAXIS_PRODUCTION_MIGRATION_ROADMAP.md), [Linux recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md), and [Knox SSO contract](TECHAXIS_KNOX_SSO_INTEGRATION.md). The roadmap is a plan; this file records execution. Read existing evidence before asking for new commands. Do not restart at Step 1. Continue one small verified step at a time; wait for owner to paste actual terminal output before treating a step as complete. Do not deploy or modify code without explicit owner approval. Keep this checkpoint updated after each material milestone, including commands, results, decisions, blockers and exact next step. Never put credentials or employee records into this file.

Application baseline before documentation commits: `a09768fdbe49fa1042eb4f7581760b81c2f44f8e` (latest For You redesign, Knox, Research visibility changes). Roadmap commit: `c9c96858309267bbe8a99b69efcdf45ccfc4abf1`. Owner's dev source is `C:\scrappyV3`; local sync/test status of every recent application change must be confirmed if needed. No assumption that host is on latest Phoenix.

## Agreed target architecture / non-negotiables

- Existing IP-based portal on Windows traction PC, `C:\App_Portable`, remains live and untouched during preparation. It is the current generation source. No independent second production scheduler or duplicate Samsung API consumption.
- New independent Windows scheduler worker proposed at `C:\TechAXis_Worker`, retaining backend package layout and compatible copies of Python and required models, no worker frontend. New directory has NOT been created. Dedicated START_SCHEDULER.bat and explicit role controls still need implementation.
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
| Step 3: sizes, runtime names, hub cache, safe env flags | PENDING | Commands below already sent, output not yet received |
| Remaining dependency and safe backup inventory | PENDING | Use Step 3 evidence first |
| Create independent worker and copy allowlisted components | NOT STARTED | No copy or mkdir yet |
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
`Get-PSDrive -Name C`: UsedGB=111.69, FreeGB=88.31 (PowerShell /1GB units). Enough headroom appears plausible, but actual component sizes and working-space requirements remain unverified.

MiniLM is used by embeddings/Gatekeeper/clustering; BART is local summarization fallback; distilbert sentiment and FLAN-T5 may be needed by existing backend paths; Korean model serves translation. Keep all five weight directories initially if size/compatibility allows, then determine exact required model assets from code and preflight. `models/hub` contents unknown. Separate Docling venv/wheelhouse likely not needed by pure generation worker, but confirm imports and dependencies before excluding. Do not copy old active runtime wholesale.

## EXACT NEXT STEP — Await Step 3 PowerShell outputs

Owner was about to paste these four outputs. If already supplied in the current conversation, analyze them; otherwise request just the missing outputs. Commands are read-only and were already provided. Do not proceed directly to copying or starting the worker.

### 3.1 Directory sizes

```powershell
$paths = @(
    "C:\App_Portable\python_embed",
    "C:\App_Portable\backend\model_weights",
    "C:\App_Portable\backend\models",
    "C:\App_Portable\backend\.docling-venv",
    "C:\App_Portable\backend\news_scrapper\runtime"
)
foreach ($path in $paths) {
    $size = (Get-ChildItem $path -Recurse -File -Force |
        Measure-Object Length -Sum).Sum
    [PSCustomObject]@{
        Path = $path
        SizeGB = [math]::Round($size / 1GB, 2)
    }
}
```

### 3.2 Runtime top-level names only

```powershell
Get-ChildItem C:\App_Portable\backend\news_scrapper\runtime -Force |
    Select-Object Mode, Name, Length
```

### 3.3 Cached model names only

```powershell
Get-ChildItem C:\App_Portable\backend\models\hub -Force |
    Select-Object Mode, Name
```

### 3.4 Non-secret config allowlist

```powershell
Get-Content C:\App_Portable\backend\.env |
    Select-String '^(NEWSSCRAPPER_ENV|SENSE_MODEL_ROOT|NEWSSCRAPPER_RUNTIME_DIR|VENTURE_LENS_RUNTIME_DIR|SCHEDULER_ENABLED|SCHEDULER_INTERVAL_SECONDS|UNIFIED_CORPUS_ENABLED|INTELLIGENCE_SQLITE_AUTHORITATIVE|INTELLIGENCE_SQLITE_SHADOW_ENABLED|HF_HOME|HF_HUB_OFFLINE|TRANSFORMERS_OFFLINE|KOREAN_TRANSLATION_MODEL_PATH)='
```

## After Step 3 (not approved execution yet)

Classify worker assets, shared public intelligence, training model/cache and employee/private stores. Confirm disk headroom, embedded Python path configuration and installed dependencies, actual scheduler status and corpus storage/health, model files and any external absolute paths. Check existing backup and safe copy scope. Then propose exact folder creation/copy commands for owner's approval, with no writes to App_Portable and no second scheduler. Use fresh paths and allowlisted seed state only. Code work must address explicit worker/application roles, publication and safe scheduler ownership transfer before production execution. Record remaining unknowns and decisions in this file; update the checkpoint each time a step is verified.

## Linux evidence and follow-up

The Linux machine has been used for previous feasibility migration in another conversation. No new Linux commands have been executed in this roadmap session. Actual host/IP/service/runtime paths must be recovered, not inferred from START_SENSE.bat. Owner will paste [the recovery prompt](TECHAXIS_LINUX_MIGRATION_RECOVERY_PROMPT.md) into the old chat and bring back its report. Preserve prior work and reconcile it with Knox target before Linux modifications.

## Change log

- 2026-12-10: roadmap and recovery prompt committed to Phoenix; no application changes.
- 2026-12-10: traction inventory Steps 1 and 2 completed from owner-provided outputs; Step 3 requested. This checkpoint created before Step 3 results. No operational changes.
