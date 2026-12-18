# Discovery Hunt — Linux backend deployment and rollback cheatsheet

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


Updated 18 December 2026 IST. Owner authorized preparing production Hunt deployment and explicitly requested backup first, context persistence, then source replacement and controlled backend restart.

## Status and next action
Candidate source: Phoenix 54bcac3604ecbf3c68ea6696236d7cd5f0f56eab.
Sampark frontend files have been shared according to owner; actual frontend rebuild/deployment not confirmed.
**BACKUP CONFIRMED by owner terminal output at 13:24 IST:**
`/data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493`

Owner supplied BACKUP READY and “Backend still running. No files replaced or settings changed.” Manifest/PID details were intentionally not pasted. Use this exact baseline for this rollout; do not substitute a newer backup taken after replacement. Candidate upload/replacement/restart remain pending.
No backend replacement, configuration change, Hunt activation or restart has been performed by assistant. The BACKUP READY path is recorded above. Preserve it throughout installation and rollback. Commands execute on the owner's private Linux host, not this assistant's environment.

## Scope
Linux release /data/AUTO/s.vineet/techaxis/releases/production, source under backend.
Six candidate runtime source files:
- main.py
- news_scrapper/application.py
- news_scrapper/recommendation/router.py
- news_scrapper/discovery_hunt/__init__.py
- news_scrapper/discovery_hunt/service.py
- news_scrapper/discovery_hunt/router.py

.env is edited locally only after source/frontend are ready, never replaced by a DEV .env. Source files that already exist must be restored from the host baseline on rollback; do not assume every discovery_hunt file was absent. Existing local customizations in the three composition/product files must be preserved when integrating the Hunt hooks; copying entire Phoenix files may also bring unrelated source differences. Do not perform a whole-repository git pull into production to deploy just this feature.

## Baseline backup
Private timestamped directory under production/backups/hunt_before_deploy_<timestamp>. Contains files/ copies of all existing target files including .env, manifest recording existed/absent states and copied-file hashes, original backend PID/arguments, configured Hunt DB path and its existence. Existing production Hunt DB, if any, is backed up using SQLite's online backup API, not a raw live DB/WAL copy. Protected umask/private parent keeps the actual .env backup off GitHub and out of shared output.
This is a scoped feature backup, not an entire production-system or employee-data backup.

Historical backup command (already completed; do not rerun to replace the baseline after deploying):
```bash
/data/AUTO/s.vineet/techaxis/venv/bin/python -B - <<'PY'
from pathlib import Path
from datetime import datetime
from dotenv import dotenv_values
import hashlib, json, os, re, shutil, sqlite3, subprocess

os.umask(0o077)
release = Path("/data/AUTO/s.vineet/techaxis/releases/production")
backend = release / "backend"
paths = [".env", "main.py", "news_scrapper/application.py",
         "news_scrapper/recommendation/router.py",
         "news_scrapper/discovery_hunt/__init__.py",
         "news_scrapper/discovery_hunt/service.py",
         "news_scrapper/discovery_hunt/router.py"]
output = subprocess.check_output(["ss", "-ltnp", "sport = :18080"], text=True)
pids = set(re.findall(r"pid=(\d+)", output))
if len(pids) != 1:
    raise SystemExit("Expected the existing backend on 18080; nothing changed.")
pid = int(pids.pop())
process = Path(f"/proc/{pid}")
if (process / "cwd").resolve() != backend.resolve():
    raise SystemExit("Backend path differs; nothing changed.")
argv = [x.decode() for x in (process / "cmdline").read_bytes().split(b"\0") if x]
backup = release / "backups" / ("hunt_before_deploy_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
backup.mkdir(parents=True, mode=0o700)
manifest = {"backend": str(backend), "pid": pid, "argv": argv, "files": []}
for relative in paths:
    source = backend / relative
    entry = {"path": relative, "existed": source.is_file()}
    if source.is_file():
        saved = backup / "files" / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, saved)
        entry["sha256"] = hashlib.sha256(saved.read_bytes()).hexdigest()
    manifest["files"].append(entry)
config = dotenv_values(backend / ".env")
runtime = Path(config["NEWSSCRAPPER_RUNTIME_DIR"])
database = runtime / "discovery_hunt/discovery_hunt.db"
manifest["hunt_database"] = str(database)
manifest["hunt_database_existed"] = database.is_file()
if database.is_file():
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as source:
        with sqlite3.connect(backup / "discovery_hunt.db") as destination:
            source.backup(destination)
(backup / "manifest.json").write_text(json.dumps(manifest, indent=2))
print("BACKUP READY:", backup)
print("Backend still running. No files replaced or settings changed.")
PY
```

Only paste the BACKUP READY path and success text; never paste .env contents.

## Replacement and startup order — prepare after backup result
1. Record the exact host baseline path from above in this document.
2. Stage candidate six files separately, maintaining relative paths. Compile Python candidates before changing the live set; this is the essential import/syntax gate, not an extended validation campaign.
3. Pause only the existing Linux Uvicorn process using its captured identity; preserve launcher/cwd/host/port/workers/proxy options. If the actual service is managed, use its manager. Do not kill all Python processes.
4. Replace the six source files as one backed-up release operation. Preserve all unrelated source/runtime files. On ordinary copy/import/start failure, restore the baseline source/.env set before retrying.
5. Leave existing production environment, sampark_sso/trusted gateways, scheduler=false and pipeline=false unchanged. No DEV identity, no demo seeding, no DEV DB transfer.
6. Set DISCOVERY_HUNT_ENABLED=true, DISCOVERY_HUNT_DEV_REPLAY=false and one explicit approved timezone-aware DISCOVERY_HUNT_START_AT only when frontend/backend are ready. Generate the real launch timestamp once if launching immediately, then preserve it on restarts. Exactly seven days from that timestamp. No approved exact timestamp recorded yet.
7. Restart using the original backend launch settings and normal logging. Confirm listener/startup result, then use Sampark for one launch flow; do not repeatedly reset live participants.
8. Record exact installed files, configuration delta, startup log and actual outcome here. Do not mark successful from file copy alone.

## Recovery if portal breaks
Do not delete the Hunt folder first while main.py/application.py/recommendation/router.py still import it: that causes ModuleNotFoundError. Restore the complete baseline code/.env set together.

- Stop only the new/affected Linux backend instance. If import/startup failed and no listener exists, do not assume the old recorded PID is still current; identify its current process or confirm it exited.
- Read manifest.json from the baseline backup. For every listed path with existed=true, restore files/<relative path> to backend/<relative path>, creating parent directories as needed.
- For a listed path with existed=false, remove only that newly added file from backend if present. Never recursively delete unrelated packages/runtime stores. Restore original composition files along with package files before restart.
- Restore the baseline .env from the private backup; preserve baseline SSO/trust/admin/production settings. No need to invent a different identity mode.
- Retain failed candidates/logs separately for diagnosis.
- Restart using the original captured argv/cwd and the normal production environment/service manager. Keep the new startup log and baseline backup. Do not start duplicate listeners.
- Existing Hunt participants created since rollout should normally be preserved. A code rollback does not require wiping/restoring the Hunt DB. If the Hunt DB itself is corrupt and restoring its baseline is separately authorized, stop the backend first, quarantine the current DB and WAL/SHM files, then restore the online snapshot. Such restoration can discard post-backup participants; do not do it automatically.
- If Hunt DB was absent before launch, preserve/quarantine any newly created Hunt DB for recognition/recovery rather than silently deleting participation history. The restored old backend will simply not use it.
- Do not restore or delete intelligence.db, analytics, VOC, reactions, preferences, saved stories, internal contributions/media, notifications or sync checkpoints as part of Hunt rollback.
- The Sampark team must retain its previous built frontend artifact before publishing. Linux backend rollback alone is not rollback of the independently hosted Sampark frontend. If needed, the team redeploys that prior artifact; copying Linux source does not restore the Sampark UI.
- Emergency feature disable (if backend otherwise healthy): set DISCOVERY_HUNT_ENABLED=false and perform the normal config reload/restart, preserving DB. A startup/import failure needs source rollback, not just that flag.

## Traxon
No worker files/.env/runtime or forward-sync settings change for this Hunt deployment. Leave the headless intelligence producer running normally. No Hunt database replication.

## Related references
TECHAXIS_CURRENT_CONTEXT.md, TECHAXIS_DISCOVERY_HUNT.md and TECHAXIS_LINUX_CONTENT_LAUNCH_HANDOFF_2026-12-17.md.
PDF download is a separate Sampark two-file patch (SriDDocumentModal.jsx and ArticleModal.jsx), not a Linux backend dependency.

## Current continuation after backup acknowledgement

Stage exactly the six candidate source files from pinned Phoenix application revision 54bcac3604ecbf3c68ea6696236d7cd5f0f56eab into a Windows packet named techaxis-hunt-backend-54bcac36.zip; upload to the existing Linux user's home. Do not include .env, images, DEV/demo DBs, or an entire runtime/repository. Uploaded packet should preserve the six relative paths listed above. Windows Compress-Archive can emit backslash member separators: Linux installation MUST normalize backslashes before mapping entries into candidate paths, rather than blindly using extractall. This lesson follows the earlier media incident.

After packet upload: stage normalized files, compile the six candidates before touching live source, use the recorded baseline manifest and current backend identity for a scoped stop/replacement/restart with rollback. Initially keep DISCOVERY_HUNT_ENABLED=false and DEV_REPLAY=false; the exact approved production launch timestamp and Sampark frontend readiness are still unconfirmed. Activation is a later explicit configuration step, not permission to use the DEV identity or demo entries. No live install/restart has occurred at this checkpoint.

## Owner's local package uploaded — next install/restart pending
Owner cannot access GitHub from the PC and declined the GitHub-download packaging command. Used the replacement PowerShell command to package the six existing files from C:\\scrappyV3 instead. Actual SCP transcript confirms techaxis-hunt-backend-local.zip, 94KB, uploaded successfully to Linux home; HUNT BACKEND PACKAGE UPLOADED printed. These are the owner's current DEV files, not independently hash-proven equal to the pinned Phoenix revision. No .env, images or databases in packet.

Prepared deploy/linux/deploy_hunt_backend_local.py, also supplied inline for saving as ~/deploy_hunt_backend_local.py because the host cannot fetch GitHub. It uses the confirmed 13:24 baseline and owner's local ZIP, normalizes Windows ZIP separators, requires six named Python files and compiles before stopping the current standalone backend. Captures original process environment privately under baseline/launch_environment.json (contains secrets: never upload/paste), restarts existing argv/cwd with current production environment, and preserves other .env settings while setting only Hunt enabled/replay false. Hunt activation and launch timestamp remain separate after frontend readiness. Existing employee and Hunt DB state is untouched.

On ordinary install/start failure it restores baseline files/.env and starts the former launcher when the port is free; if a backend remains running or another process appears it stops rather than overwrite files under that process. --rollback restores baseline existed files and removes only newly added listed files, preserving runtime/participation history. The helper refuses a changed launcher or a service-managed backend; do not bypass that guard by broad process killing. Explicit rollback command: /data/AUTO/s.vineet/techaxis/venv/bin/python -B ~/deploy_hunt_backend_local.py --rollback.

Helper compilation and a disposable fixture for restoring existing files/removing newly added files while preserving unrelated files passed. Actual Linux replacement, startup, automatic rollback and full portal acceptance are not observed yet. Wait for owner terminal output before marking deployment successful.

## Latest live leaderboard patch — local upload confirmed; reset requested

Owner SCP output confirms ~/techaxis-hunt-leaderboard-patch.zip (4840 bytes) uploaded from the DEV PC. Packet contains only flat router.py and service.py from C:\\scrappyV3\\news_scrapper\\discovery_hunt. This is the incremental verified-Knox/Settings leaderboard revision from 78826108; installed local bytes are not independently hash-proven equal to GitHub.

Owner explicitly requested resetting only the production discovery_hunt database so the Sampark test team can play again. Explained: deleting/resetting this DB resets ALL participants' invitations/progress/times/leaderboard, not just test employees. It does not restart the fixed campaign window, whose end stays December25 14:31:15 IST. Do not touch intelligence.db, analytics, VOC, recommendation/saved or discovery_hunt_dev.db.

Prepared deploy/linux/hunt_leaderboard_patch.py, supplied inline as ~/hunt_leaderboard_patch.py because host cannot download GitHub. Uses existing home deploy_hunt_backend_local.py ONLY for stop/start/listener helper functions; does not invoke its installer or reset .env flags. Stages/compiles two files before stop; saves fresh code, private launch metadata and an .env reference under production/backups/hunt_leaderboard_before_<nanoseconds>. With --reset-hunt-db, after graceful stop creates consistent Hunt-only SQLite snapshot and moves ONLY discovery_hunt.db and its exact -wal/-shm/-journal sidecars to original_database in the fresh backup, removing them from the live runtime. No other DB or directory is removed. Normal application requests create a fresh production Hunt DB on first use.

Starts with current argv/environment/cwd, preserving enabled=true/replay=false and existing start/expiry. Ordinary failed patch/start restores the previous pair and consistent Hunt DB snapshot, and restarts when port is safely free. If an unexpected backend remains, rollback pauses rather than modifying files under it. Manual --rollback <fresh backup path> restores code only, preserving newly collected participant state; explicit --restore-hunt-db additionally restores/quarantines Hunt DB state and should only be used if needed. Both modes stop the intended backend first.

Syntax and isolated exact-filename reset/restore fixture checked; intelligence.db and discovery_hunt_dev.db remained unchanged in fixture. Live Linux patch/reset/restart is ISSUED/PENDING; no result yet. Preserve original 13:24 baseline too, but do not use it for ordinary rollback of just this incremental patch.
