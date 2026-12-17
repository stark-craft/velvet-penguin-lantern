#!/usr/bin/env python3
"""Install business-content data only; never deploy application source or .env."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import socket
import stat
import subprocess
import time
import uuid
import zipfile

COMPONENTS = ("contributions.json", "covers", "originals", "contributions.json.bak")
PDF_STORY = "ic_dd8bfed2435b440c927016da9717c1b1"


def digest(path):
    checksum = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def prepare(archive, expected, incoming):
    if digest(archive) != expected.lower():
        raise RuntimeError("Archive SHA256 does not match; live content unchanged.")
    incoming.mkdir()
    seen = set()
    with zipfile.ZipFile(archive) as packet:
        if sum(item.file_size for item in packet.infolist()) > 2 * 1024**3:
            raise RuntimeError("Archive exceeds the 2 GiB extraction limit.")
        for info in packet.infolist():
            name = info.filename.replace("\\", "/").rstrip("/")
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith("/") or ":" in name
                or any(part in {".", ".."} for part in name.split("/"))
                or name in seen or stat.S_ISLNK(info.external_attr >> 16)
                or not (name == "contributions.json" or parts[0] in {"covers", "originals"})):
                raise RuntimeError("Unexpected or unsafe archive entry.")
            seen.add(name)
            target = incoming.joinpath(*parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with packet.open(info) as source, target.open("xb") as out:
                    shutil.copyfileobj(source, out)
    data = json.loads((incoming / "contributions.json").read_text(encoding="utf-8-sig"))
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, dict):
        raise RuntimeError("Snapshot has no contribution items object.")
    missing = 0
    for key, record in items.items():
        if not isinstance(record, dict) or record.get("id") != key:
            raise RuntimeError("Contribution record ID mismatch.")
        for field, folder in (("cover", "covers"), ("secondary_cover", "covers"), ("source_document", "originals")):
            reference = record.get(field) or {}
            if not isinstance(reference, dict):
                raise RuntimeError("Invalid media reference.")
            filename = reference.get("file")
            if not filename:
                continue
            if not isinstance(filename, str) or Path(filename).name != filename or "\\" in filename or ":" in filename or filename in {".", ".."}:
                raise RuntimeError("Media reference must be a stored basename.")
            media = incoming / folder / filename
            if not media.is_file():
                missing += 1
            if key == PDF_STORY and field == "source_document":
                if not media.is_file():
                    raise RuntimeError("The code-migration story's PDF is missing from this ZIP. Restore it at source and re-upload; live content unchanged.")
                with media.open("rb") as document:
                    if b"%PDF-" not in document.read(1024):
                        raise RuntimeError("The code-migration attachment is not a PDF.")
    for folder in ("covers", "originals"):
        (incoming / folder).mkdir(exist_ok=True)
    if missing:
        print(f"WARNING: {missing} other source media references are missing; snapshot will preserve the source as supplied.", flush=True)
    return len(items)


def move_content(content, incoming, saved):
    """Called with the backend stopped. Caller owns rollback on any failure."""
    saved.mkdir()
    for name in COMPONENTS:
        old = content / name
        if old.exists():
            old.rename(saved / name)
    for name in COMPONENTS[:3]:
        (incoming / name).rename(content / name)
    # JsonStore must not resurrect the preceding mock snapshot as fallback.
    shutil.copy2(content / "contributions.json", content / "contributions.json.bak")


def restore_content(content, saved, failed, original_names):
    failed.mkdir()
    for name in COMPONENTS:
        if (saved / name).exists():
            if (content / name).exists():
                (content / name).rename(failed / name)
            (saved / name).rename(content / name)
        elif name not in original_names and (content / name).exists():
            (content / name).rename(failed / name)


def listeners(port):
    result = subprocess.run(["ss", "-ltnp", f"sport = :{port}"], check=True, capture_output=True, text=True)
    return {int(value) for value in re.findall(r"pid=(\d+)", result.stdout)}


def live(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


def stop(pid):
    if live(pid):
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 60
    while live(pid) and time.monotonic() < deadline:
        time.sleep(.25)
    if live(pid):
        raise RuntimeError("Backend did not stop gracefully; refusing to change its files or force-kill it.")


def launch(argv, cwd, environment, log, host, port):
    with log.open("ab") as output:
        process = subprocess.Popen(argv, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
    print(f"Backend starting: PID {process.pid}; log {log}", flush=True)
    try:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Backend exited. Inspect {log}")
            if process.pid in listeners(port):
                try:
                    with socket.create_connection((host, port), timeout=2):
                        return process
                except OSError:
                    pass
            time.sleep(.5)
        raise RuntimeError(f"Backend did not listen within 180s. Inspect {log}")
    except Exception:
        if process.poll() is None:
            stop(process.pid)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--release", type=Path, default=Path("/data/AUTO/s.vineet/techaxis/releases/production"))
    args = parser.parse_args()
    release = args.release.resolve()
    backend = release / "backend"
    pids = listeners(18080)
    if len(pids) != 1:
        raise RuntimeError("Expected one running Linux backend on port 18080; no files changed.")
    pid = pids.pop()
    proc = Path(f"/proc/{pid}")
    if proc.stat().st_uid != os.getuid() or (proc / "cwd").resolve() != backend.resolve():
        raise RuntimeError("Backend owner/cwd mismatch; no files changed.")
    argv = [part.decode() for part in (proc / "cmdline").read_bytes().split(b"\0") if part]
    if "main:app" not in argv or not any("uvicorn" in part for part in argv) or "--reload" in argv:
        raise RuntimeError("Expected the existing standalone Uvicorn launcher; no files changed.")
    for flag in ("--workers", "--workers=1"):
        if flag in argv and flag == "--workers" and argv[argv.index(flag)+1] != "1":
            raise RuntimeError("Expected single-worker backend.")
    if any(part.startswith("--workers=") and part != "--workers=1" for part in argv):
        raise RuntimeError("Expected single-worker backend.")
    if any(line.rsplit("/", 1)[-1].endswith(".service") for line in (proc / "cgroup").read_text().splitlines()):
        raise RuntimeError("Backend is service-managed; use its existing service manager. No files changed.")
    environment = dict(part.decode().split("=", 1) for part in (proc / "environ").read_bytes().split(b"\0") if b"=" in part)
    from dotenv import dotenv_values
    settings = {**dotenv_values(backend / ".env"), **environment}
    if settings.get("TECHAXIS_DEPLOYMENT_ROLE") != "application_server" or settings.get("TECHAXIS_IDENTITY_MODE") != "sampark_sso":
        raise RuntimeError("Expected the existing application-server/Sampark configuration; no files changed.")
    if any(str(settings.get(key) or "").lower() in {"1", "true", "yes", "on"} for key in ("SCHEDULER_ENABLED", "SAMSUNG_PIPELINE_ENABLED")):
        raise RuntimeError("Linux scheduler/pipeline must remain disabled; no files changed.")
    runtime = Path(settings.get("NEWSSCRAPPER_RUNTIME_DIR") or "")
    if not runtime.is_absolute():
        raise RuntimeError("Configured Linux runtime must be explicit and absolute; no files changed.")
    content = runtime.resolve() / "internal_content"
    if not (content / "contributions.json").is_file() or any((content / name).is_symlink() for name in COMPONENTS):
        raise RuntimeError("Expected the existing contribution store and ordinary media directories; no files changed.")
    host = "107.108.92.189"
    if "--host" in argv:
        host = argv[argv.index("--host")+1]
    for argument in argv:
        if argument.startswith("--host="):
            host = argument.partition("=")[2]
    host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    stamp = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    backup = release / "backups" / ("srid_content_" + stamp)
    backup.mkdir(parents=True)
    if backup.stat().st_dev != content.stat().st_dev:
        raise RuntimeError("Backup and content must share a filesystem; no live files changed.")
    incoming = backup / "incoming"
    count = prepare(args.archive.expanduser().resolve(), args.sha256, incoming)
    expected_json = digest(incoming / "contributions.json")
    print(f"Verified snapshot: {count} records. Target: {content}", flush=True)
    print(f"Backup: {backup}", flush=True)
    original_names = {name for name in COMPONENTS if (content / name).exists()}
    notification = content / "internal_notifications.json"
    saved = backup / "previous"
    log = release / "logs" / ("backend_srid_" + stamp + ".log")
    log.parent.mkdir(exist_ok=True)
    with log.open("ab"):
        pass
    stop(pid)
    try:
        if listeners(18080):
            raise RuntimeError("Another backend took the port; no content changed.")
        notification_hash = digest(notification) if notification.exists() else None
        move_content(content, incoming, saved)
        if digest(content / "contributions.json") != expected_json:
            raise RuntimeError("Installed JSON differs from snapshot.")
        if (digest(notification) if notification.exists() else None) != notification_hash:
            raise RuntimeError("Notification store unexpectedly changed.")
        launch(argv, backend, environment, log, host, 18080)
    except Exception:
        if listeners(18080):
            raise RuntimeError(f"A backend is still listening; automatic rollback paused. Backup retained at {backup}.")
        restore_content(content, saved, backup / "failed", original_names)
        launch(argv, backend, environment, log, host, 18080)
        print(f"Previous content restored. Backup: {backup}", flush=True)
        raise
    print("SRI-D SNAPSHOT INSTALLED — backend listening; refresh Sampark.")
    print(f"Archive SHA256: {args.sha256.lower()}")
    print(f"Backup: {backup}")
    print("Notifications preserved. No source, .env, intelligence DB or Discovery Hunt changes.")


if __name__ == "__main__":
    main()
