"""Private, additive Analytics 2.0 storage. No web-facing read API yet."""
from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from news_scrapper.engagement_time import IST, day_bounds, validate_interval, summarize_intervals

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
CREATE INDEX IF NOT EXISTS activity_occurred ON activity_events(occurred_at);
CREATE INDEX IF NOT EXISTS activity_viewer_occurred ON activity_events(viewer_id,occurred_at);
CREATE TABLE IF NOT EXISTS engagement_intervals (
    interval_id TEXT PRIMARY KEY,
    viewer_id TEXT NOT NULL REFERENCES viewers(viewer_id),
    start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL CHECK(end_ms > start_ms),
    surface TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('active', 'idle')),
    article_id TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS engagement_viewer_time
    ON engagement_intervals(viewer_id, start_ms, end_ms);
CREATE INDEX IF NOT EXISTS engagement_end ON engagement_intervals(end_ms);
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
    "research_source_open", "workflow_select", "workflow_approve",
    "workflow_remove_selected", "workflow_remove_approved",
}
SURFACES = {
    "for_you", "all_news", "shared_briefing", "samsung_news", "research",
    "following", "hidden", "history", "search", "search_results", "create", "voc", "review",
    "approved", "gatekeeper", "sources", "scheduler", "analytics", "access",
}
CLIENT_ACTIVITY = {"workspace_visit", "research_open", "research_watch", "research_unwatch",
                   "research_source_open", "samsung_navigation"}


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
    if action == "analytics_individual_access":
        target = detail.get("target")
        if isinstance(target, str) and (target == "viewer_list" or target.startswith("browser:")):
            result["target"] = target[:80]
        for key in ("from", "to"):
            value = detail.get(key)
            if isinstance(value, str) and len(value) == 10:
                result[key] = value
        return result
    if action == "samsung_navigation":
        result["surface"] = "samsung_news"
        value = detail.get("navigation")
        if isinstance(value, str) and value in {"internal", "global", "local", "home", "all"}:
            result["navigation"] = value
        kind, location = detail.get("kind"), detail.get("location")
        if kind in ("region", "country", "business", "regional") and isinstance(location, str):
            # Only bounded newsroom identifiers, not free-text search or URLs.
            if 0 < len(location) <= 80 and all(c.isalnum() or c in " -_&" for c in location):
                result.update(kind=kind, location=location)
        return result
    if action in {"daily_briefing_open", "adaptive_onboarding_complete"}:
        return {"surface": "for_you"}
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
            db.execute("INSERT OR IGNORE INTO schema_migrations VALUES (?, ?)",
                       ("003_engagement_intervals", now.isoformat()))
            self._purge(db, now)
        self.ready = True

    def _cutoff(self, now):
        return (now.date() - timedelta(days=self.retention_days - 1)).isoformat()

    def _purge(self, db, now):
        db.execute("DELETE FROM activity_events WHERE recorded_day < ?", (self._cutoff(now),))
        lower, _ = day_bounds((now.astimezone(IST).date() - timedelta(days=self.retention_days - 1)).isoformat())
        db.execute("DELETE FROM engagement_intervals WHERE end_ms <= ?", (lower,))
        db.execute("DELETE FROM viewers WHERE NOT EXISTS "
                   "(SELECT 1 FROM activity_events e WHERE e.viewer_id=viewers.viewer_id) "
                   "AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.viewer_id=viewers.viewer_id) "
                   "AND NOT EXISTS (SELECT 1 FROM engagement_intervals i WHERE i.viewer_id=viewers.viewer_id)")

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
                                  "source_open", "why_this_story_open", "daily_briefing_open"} or not event_id:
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

    def record_engagement(self, browser_key, intervals, *, now=None):
        """Store one bounded telemetry batch; calculate overlap only when reading."""
        if not self.ready or not browser_key or not isinstance(intervals, list):
            return 0
        now = now or utc_now()
        now_ms = int(now.timestamp() * 1000)
        day = now.date().isoformat()
        viewer = "browser:" + digest(browser_key)
        accepted = 0
        with closing(self._connect()) as db, db:
            for value in intervals[:64]:
                row = validate_interval(value, now_ms, SURFACES)
                if row is None:
                    continue
                start, end, surface, state, article, title = row
                if article and ("://" in article or "@" in article):
                    article = "ref:" + digest(article)
                article = article[:256]
                # Identity is server-derived; the client cannot nominate another viewer.
                interval_id = digest(viewer, start, value['end_ms'], surface, state, article)
                db.execute("INSERT OR IGNORE INTO viewers VALUES (?, ?, ?, ?)",
                           (viewer, "browser", now.isoformat(), now.isoformat()))
                accepted += db.execute(
                    "INSERT OR IGNORE INTO engagement_intervals VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (interval_id, viewer, start, end, surface, state, article, title),
                ).rowcount
            if accepted:
                db.execute("UPDATE viewers SET last_seen=? WHERE viewer_id=?", (now.isoformat(), viewer))
            if self._last_purge_day != day:
                self._purge(db, now)
        self._last_purge_day = day
        return accepted

    def recommendation_read_intervals(self, browser_key, start_ms, end_ms):
        """Read only the requesting browser's recent news reading intervals.
        No employee labels, queries, research or administrative activity."""
        if not self.ready or not browser_key:
            return []
        viewer = "browser:" + digest(browser_key)
        with closing(self._connect()) as db:
            return db.execute(
                "SELECT start_ms,end_ms,surface,state,article_id,title FROM engagement_intervals "
                "WHERE viewer_id=? AND start_ms>=? AND end_ms>? AND start_ms<? "
                "ORDER BY start_ms DESC LIMIT 20000",
                (viewer, start_ms, start_ms, end_ms),
            ).fetchall()

    def engagement_summary(self, day=None):
        """Local/admin integration seam; never expose without access controls."""
        day = day or utc_now().astimezone(IST).date().isoformat()
        lower, upper = day_bounds(day)
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        grouped = {}
        with closing(self._connect()) as db:
            for viewer, *row in db.execute(
                "SELECT viewer_id, start_ms, end_ms, surface, state, article_id, title "
                "FROM engagement_intervals WHERE end_ms > ? AND start_ms < ? "
                "ORDER BY viewer_id, start_ms", (lower, upper),
            ):
                grouped.setdefault(viewer, []).append(row)
        return {"day": day, "timezone": "Asia/Kolkata", "viewers": [
            {"viewer_id": viewer, **summarize_intervals(rows, lower, upper)}
            for viewer, rows in grouped.items()
        ]}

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
