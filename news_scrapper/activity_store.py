"""Private, additive Analytics 2.0 storage. No web-facing read API yet."""
from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    name TEXT PRIMARY KEY, applied_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS viewers (
    viewer_id TEXT PRIMARY KEY,
    identity_kind TEXT NOT NULL CHECK(identity_kind IN ('browser', 'legacy_device')),
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    viewer_id TEXT NOT NULL REFERENCES viewers(viewer_id),
    started_at TEXT NOT NULL, ended_at TEXT,
    active_ms INTEGER NOT NULL DEFAULT 0 CHECK(active_ms >= 0)
);
CREATE TABLE IF NOT EXISTS activity_events (
    event_id TEXT PRIMARY KEY,
    viewer_id TEXT NOT NULL REFERENCES viewers(viewer_id),
    session_id TEXT REFERENCES sessions(session_id),
    occurred_at TEXT, legacy_timestamp TEXT,
    recorded_day TEXT NOT NULL, action TEXT NOT NULL,
    profile TEXT NOT NULL, detail_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS activity_viewer_time
    ON activity_events(viewer_id, recorded_day, occurred_at);
CREATE INDEX IF NOT EXISTS activity_action_day
    ON activity_events(action, recorded_day);
CREATE INDEX IF NOT EXISTS activity_day ON activity_events(recorded_day);
"""

# Only known content interactions may retain content identifiers. Search
# queries, free text, VOC messages, raw IPs, URLs and emails are not copied.
CONTENT_ACTIONS = {
    "article_click", "dossier_open", "dossier_dwell", "source_open",
    "why_this_story_open", "vote", "vote_interested", "vote_not_interested",
    "save_for_later", "save_for_later_remove", "select", "batch_select",
    "approve", "hide_personal", "restore_personal_hidden", "remove_selected",
    "remove_approved", "archive_import", "like", "dislike", "reaction_clear",
    "qualified_impression", "research_open", "research_watch", "research_unwatch",
}
SURFACES = {
    "for_you", "all_news", "shared_briefing", "samsung_news", "research",
    "following", "hidden", "history", "search", "search_results", "create", "voc", "review",
    "approved", "gatekeeper", "sources", "scheduler", "analytics", "access",
}
CLIENT_ACTIVITY = {"workspace_visit", "research_open", "research_watch", "research_unwatch"}


def utc_now():
    return datetime.now(timezone.utc)


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def projected_detail(action, detail):
    if not isinstance(detail, dict):
        return {}
    result = {}
    if action in CONTENT_ACTIONS or action in {"workspace_visit", "export_generated"}:
        surface = detail.get("surface")
        if isinstance(surface, str) and surface in SURFACES:
            result["surface"] = surface
    if action == "workspace_visit":
        return result
    if action == "export_generated":
        if detail.get("format") in ("ppt", "excel", "word", "pptx", "xlsx", "docx", "pdf", "html"):
            result["format"] = detail["format"]
        count = detail.get("item_count")
        if type(count) is int and 0 <= count <= 10000:
            result["item_count"] = count
        return result
    if action not in CONTENT_ACTIONS:
        return {}
    for key in ("article_key", "article_id", "id", "title"):
        value = detail.get(key)
        if isinstance(value, str) and value.strip():
            # An existing article identifier can be a URL. Hash it rather
            # than retaining its query string or credentials.
            if key != "title" and ("://" in value or "@" in value):
                value = "ref:" + digest(value)
            result[key] = value.strip()[:256]
    if action in {"research_open", "research_watch", "research_unwatch"}:
        kind = detail.get("kind")
        if kind in ("paper", "repository", "model", "dataset", "patent", "technology"):
            result["kind"] = kind
    if action in {"save_for_later", "save_for_later_remove"}:
        result["interaction"] = "follow" if action == "save_for_later" else "unfollow"
    if action == "dossier_dwell":
        active = detail.get("active_ms")
        if type(active) is int and 0 <= active <= 86_400_000:
            result["active_ms"] = active
    count = detail.get("item_count")
    if isinstance(count, int) and not isinstance(count, bool) and 0 <= count <= 10000:
        result["item_count"] = count
    return result


class ActivityStore:
    def __init__(self, path, retention_days=30):
        self.path = Path(path)
        self.retention_days = max(1, int(retention_days))
        self.ready = False
        self._last_purge_day = None

    def _connect(self):
        # Import lazily so a missing embedded SQLite DLL cannot stop TechScout.
        import sqlite3

        db = sqlite3.connect(str(self.path), timeout=1.5)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if mode.lower() != "wal":
                raise RuntimeError("Analytics SQLite requires a local WAL-capable filesystem")
            db.executescript(SCHEMA)
            now = utc_now()
            db.execute("INSERT OR IGNORE INTO schema_migrations VALUES (?, ?)",
                       ("001_activity_schema", now.isoformat()))
            self._purge(db, now)
        self.ready = True

    def _cutoff(self, now):
        return (now.date() - timedelta(days=self.retention_days - 1)).isoformat()

    def _purge(self, db, now):
        db.execute("DELETE FROM activity_events WHERE recorded_day < ?", (self._cutoff(now),))
        db.execute("DELETE FROM viewers WHERE NOT EXISTS "
                   "(SELECT 1 FROM activity_events e WHERE e.viewer_id=viewers.viewer_id) "
                   "AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.viewer_id=viewers.viewer_id)")

    @staticmethod
    def _insert(db, viewer, kind, event_id, now, day, action, profile, detail,
                occurred_at=None, legacy_timestamp=None):
        db.execute("INSERT OR IGNORE INTO viewers VALUES (?, ?, ?, ?)",
                   (viewer, kind, now, now))
        inserted = db.execute(
            "INSERT OR IGNORE INTO activity_events "
            "(event_id, viewer_id, occurred_at, legacy_timestamp, recorded_day, "
            "action, profile, detail_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (event_id, viewer, occurred_at, legacy_timestamp, day, action,
             str(profile or "")[:80], json.dumps(projected_detail(action, detail),
                                                  ensure_ascii=False)),
        ).rowcount
        if inserted:
            db.execute("UPDATE viewers SET last_seen=? WHERE viewer_id=?", (now, viewer))
        return bool(inserted)

    def record(self, *, browser_key, device_id, action, profile, detail, event_id=None):
        if not self.ready:
            return False
        now = utc_now()
        kind = "browser" if browser_key else "legacy_device"
        viewer = kind + ":" + digest(browser_key or device_id)
        identity = digest(viewer, action, event_id) if event_id else uuid.uuid4().hex
        day = now.date().isoformat()
        with closing(self._connect()) as db, db:
            inserted = self._insert(db, viewer, kind, identity, now.isoformat(), day,
                                    action, profile, detail, occurred_at=now.isoformat())
            if self._last_purge_day != day:
                self._purge(db, now)
        self._last_purge_day = day
        return inserted

    def record_browser_batch(self, browser_key, profile, events):
        """Record already accepted recommendation events in one transaction."""
        if not self.ready or not browser_key or not events:
            return 0
        now = utc_now()
        day = now.date().isoformat()
        viewer = "browser:" + digest(browser_key)
        count = 0
        with closing(self._connect()) as db, db:
            for event in events:
                action = event.get("action")
                event_id = event.get("event_id")
                if action not in {"qualified_impression", "dossier_open", "dossier_dwell",
                                  "source_open", "why_this_story_open"} or not event_id:
                    continue
                detail = event.get("detail")
                detail = dict(detail) if isinstance(detail, dict) else {}
                detail.update(article_id=event.get("article_id"),
                              surface=event.get("surface") or "for_you",
                              active_ms=event.get("active_ms"))
                count += self._insert(
                    db, viewer, "browser", digest(viewer, action, event_id),
                    now.isoformat(), day, action, profile, detail,
                    occurred_at=now.isoformat(),
                )
            if self._last_purge_day != day:
                self._purge(db, now)
        self._last_purge_day = day
        return count

    def migrate_legacy(self, path):
        """One-time snapshot of surviving events; leave source and counts intact."""
        if not self.ready:
            return 0
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM schema_migrations WHERE name=?",
                          ("002_legacy_snapshot",)).fetchone():
                return 0
            source = Path(path)
            tracker = json.loads(source.read_text(encoding="utf-8")) if source.exists() else {}
            if not isinstance(tracker, dict):
                raise ValueError("Invalid legacy tracker")
            now = utc_now()
            imported = 0
            for device_id, device in tracker.items():
                if not isinstance(device, dict):
                    continue
                days = device.get("activity", {})
                if not isinstance(days, dict):
                    continue
                viewer = "legacy_device:" + digest(device_id)
                for day, daily in days.items():
                    try:
                        parsed_day = datetime.strptime(day, "%Y-%m-%d").date()
                    except (TypeError, ValueError):
                        continue
                    if not self._cutoff(now) <= parsed_day.isoformat() <= now.date().isoformat():
                        continue
                    if not isinstance(daily, dict) or not isinstance(daily.get("events"), list):
                        continue
                    for index, event in enumerate(daily["events"]):
                        if not isinstance(event, dict):
                            continue
                        action = event.get("action")
                        if not isinstance(action, str) or not action or len(action) > 80:
                            continue
                        # Old timestamps were naive local time. Do not invent UTC.
                        stamp = event.get("timestamp")
                        stamp = stamp[:64] if isinstance(stamp, str) else None
                        imported += self._insert(
                            db, viewer, "legacy_device", digest("legacy", device_id, day, index),
                            now.isoformat(), day, action, device.get("profile"), event.get("detail"),
                            legacy_timestamp=stamp,
                        )
            db.execute("INSERT INTO schema_migrations VALUES (?, ?)",
                       ("002_legacy_snapshot", now.isoformat()))
            return imported
