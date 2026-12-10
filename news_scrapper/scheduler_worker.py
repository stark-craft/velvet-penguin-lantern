"""Headless scheduler launcher; preparation is read-only by default.

The legacy lock is a transition interlock, not a distributed lease. Actual
activation requires separately approved publication, ownership transfer and
operator sign-off. Do not run against an active legacy producer.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import closing, contextmanager
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Mapping

from core.deployment_role import authorize_worker_entry
from news_scrapper.runtime_safety import SchedulerOwnership


ROOT = Path(__file__).resolve().parents[1]
MODULES = ("uvicorn", "fastapi", "dotenv", "scrapy", "torch", "transformers",
           "sentence_transformers", "sklearn", "numpy", "requests")
MODELS = ("all-MiniLM-L6-v2", "distilbart-cnn-12-6", "distilbert-sst-2",
          "flan-t5-local", "opus-mt-tc-big-en-ko")
CREDENTIALS = ("SAMSUNG_WEB_SEARCH_CLIENT", "SAMSUNG_WEB_SEARCH_TOKEN",
               "SAMSUNG_CHAT_CLIENT", "SAMSUNG_CHAT_TOKEN", "SAMSUNG_CHAT_MODEL_ID")


def enabled(value):
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def validate_settings(root: Path, values: Mapping[str, str], *, run=False):
    """Reject inherited path overrides and accidental activation."""
    if values.get("TECHAXIS_DEPLOYMENT_ROLE") != "scheduler_worker":
        raise RuntimeError("Set TECHAXIS_DEPLOYMENT_ROLE=scheduler_worker")
    if values.get("TECHAXIS_IDENTITY_MODE", "legacy") != "legacy":
        raise RuntimeError("Worker uses isolated legacy-compatible engine config, not employee SSO")
    if values.get("NEWSSCRAPPER_ENV") != "production":
        raise RuntimeError("Expected production worker configuration")
    for key, rel in (
        ("SENSE_MODEL_ROOT", "model_weights"),
        ("NEWSSCRAPPER_RUNTIME_DIR", "news_scrapper/runtime"),
        ("VENTURE_LENS_RUNTIME_DIR", "venture_lens/runtime"),
        ("NEWSSCRAPPER_FRONTEND_DIST", "frontend/dist"),
        ("KOREAN_TRANSLATION_MODEL_PATH", "model_weights/opus-mt-tc-big-en-ko"),
    ):
        raw = values.get(key, "")
        expected = root / rel
        if not raw or not Path(raw).is_absolute() or Path(raw).resolve() != expected.resolve():
            raise RuntimeError(f"{key} must point to the worker's own {rel}")
        if not expected.resolve().is_relative_to(root.resolve()):
            raise RuntimeError(f"{key} resolves outside the worker root")
    for key in ("UNIFIED_CORPUS_ENABLED", "INTELLIGENCE_SQLITE_AUTHORITATIVE"):
        if not enabled(values.get(key)):
            raise RuntimeError(f"{key} must be enabled")
    for key in ("INTELLIGENCE_SQLITE_SHADOW_ENABLED", "FOR_YOU_ENABLED",
                "FOR_YOU_ADAPTIVE_ENABLED", "TECHAXIS_DIRECTORY_ENABLED",
                "TECHSCOUT_ACTIVITY_STORE_ENABLED", "JIRA_NEWS_ENABLED"):
        if str(values.get(key, "")).strip().lower() not in {"0", "false", "no", "off"}:
            raise RuntimeError(f"{key} must be explicitly disabled")
    for key in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        if values.get(key, "1") != "1":
            raise RuntimeError(f"{key} must be 1")
    for key in ("SCHEDULER_ENABLED", "TECHAXIS_WORKER_CUTOVER_APPROVED"):
        if run:
            if not enabled(values.get(key)):
                raise RuntimeError(f"{key} is not enabled; worker activation is not approved")
        elif str(values.get(key, "")).strip().lower() not in {"0", "false", "no", "off"}:
            raise RuntimeError(f"{key} must be explicitly false during preparation")


def inspect_database(path: Path):
    """Check only the worker snapshot, no migrations or writes."""
    if not path.is_file():
        raise RuntimeError("Worker intelligence.db missing")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        db.execute("PRAGMA query_only=ON")
        integrity = db.execute("PRAGMA quick_check").fetchone()[0]
        foreign_keys = len(db.execute("PRAGMA foreign_key_check").fetchall())
        active = db.execute("SELECT 1 FROM intelligence_metadata WHERE key='authoritative'").fetchone()
        briefings, expected = db.execute("SELECT COUNT(*), COALESCE(SUM(article_count),0) FROM briefings").fetchone()
        actual = db.execute("SELECT COUNT(*) FROM briefing_articles").fetchone()[0]
        mismatch = db.execute("""SELECT COUNT(*) FROM briefings b WHERE b.article_count <>
            (SELECT COUNT(*) FROM briefing_articles a WHERE a.filename=b.filename)""").fetchone()[0]
        latest = db.execute("SELECT filename FROM briefings WHERE article_count>0 ORDER BY mtime_ns DESC,filename DESC LIMIT 1").fetchone()
    if not (integrity == "ok" and not foreign_keys and active and expected == actual and not mismatch and latest):
        raise RuntimeError("Worker intelligence database failed validation")
    return {"briefings": briefings, "occurrences": actual, "latest": latest[0]}


def preflight(root: Path, values: Mapping[str, str], *, run=False):
    validate_settings(root, values, run=run)
    missing = [name for name in MODULES if importlib.util.find_spec(name) is None]
    if missing:
        raise RuntimeError("Missing modules: " + ", ".join(missing))
    runtime = root / "news_scrapper" / "runtime"
    for rel in ("bouncer_model.pkl", "trainingData.json", "seen_registry.json"):
        if not (runtime / rel).is_file():
            raise RuntimeError("Missing learning seed: " + rel)
    for name in ("sites.json", "sites_broadcast.json"):
        with (root / "news_scrapper" / "config" / name).open(encoding="utf-8-sig") as f:
            json.load(f)
    for name in MODELS:
        if not (root / "model_weights" / name).is_dir():
            raise RuntimeError("Missing local model directory: " + name)
    missing = [name for name in CREDENTIALS if not str(values.get(name, "")).strip()]
    if missing:
        raise RuntimeError("Missing Samsung credential settings: " + ", ".join(missing))
    report = inspect_database(runtime / "intelligence_store" / "intelligence.db")
    print("[WORKER] Paths, local model directories, module discovery, catalogs, learning seed and database OK.", flush=True)
    print("[WORKER] Corpus:", json.dumps(report), flush=True)
    print("[WORKER] Samsung credential settings present (not live-tested).", flush=True)


@contextmanager
def legacy_interlock(path: Path, root: Path):
    """Hold the existing legacy OS lock anchor without creating or rewriting it."""
    path = path.resolve(strict=True)
    if path.name != "scheduler_owner.lock.oslock" or path.is_relative_to(root.resolve()):
        raise RuntimeError("Invalid legacy scheduler lock anchor")
    # Same lock protocol as SchedulerOwnership, but never mutate its metadata
    # or create a missing anchor. The legacy source must be verified to use it.
    with path.open("r+b") as handle:
        if path.stat().st_size < 1:
            raise RuntimeError("Invalid empty legacy lock anchor")
        if not SchedulerOwnership._try_lock(handle):
            raise RuntimeError("Legacy scheduler still owns its runtime. Refusing activation.")
        try:
            yield
        finally:
            SchedulerOwnership._unlock(handle)


async def run_headless():
    authorize_worker_entry()
    from news_scrapper import application as engine
    if engine.bouncer_model is None or engine.bouncer_embedder is None:
        raise RuntimeError("Gatekeeper failed to load; refusing to scan without it")
    async with engine.lifespan(engine.app):
        if not engine.SCHEDULER_STATUS.get("scheduler_owner"):
            raise RuntimeError("Worker runtime already owned")
        print("[WORKER] Headless scheduler running; no HTTP listener.", flush=True)
        while engine.scheduler_worker and engine.scheduler_worker.is_alive():
            await asyncio.sleep(1)
        raise RuntimeError("Scheduler thread unexpectedly exited")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="Preparation preflight; no pipeline execution")
    modes.add_argument("--run", action="store_true", help="Approved cutover only")
    args = parser.parse_args(argv)
    try:
        from dotenv import load_dotenv
        if not (ROOT / ".env").is_file():
            raise RuntimeError("Worker .env missing")
        load_dotenv(ROOT / ".env", override=False)
        preflight(ROOT, os.environ, run=args.run)
        if not args.run:
            print("[WORKER] PRECHECK PASSED. No server, scheduler, trainer or live API started.", flush=True)
            return 0
        raw = os.environ.get("TECHAXIS_LEGACY_SCHEDULER_LOCK", "")
        if not raw or not Path(raw).is_absolute():
            raise RuntimeError("Explicit existing legacy lock path required for cutover")
        with legacy_interlock(Path(raw), ROOT):
            asyncio.run(run_headless())
    except KeyboardInterrupt:
        print("[WORKER] Stop requested; verify all worker children are gone before legacy restart.", flush=True)
        return 0
    except Exception as error:
        # Do not dump dotenv values or request headers in preflight output.
        print(f"[WORKER] {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
