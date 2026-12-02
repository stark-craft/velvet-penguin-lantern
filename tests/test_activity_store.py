import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from news_scrapper.engagement_time import day_bounds, summarize_intervals
from pathlib import Path

from news_scrapper.activity_store import ActivityStore


class ActivityStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "analytics.db"
        self.store = ActivityStore(self.path)
        self.store.initialize()

    def rows(self, query):
        # sqlite3's context manager does not close the connection.
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(query).fetchall()

    def record(self, key, action="article_click", detail=None, event_id=None):
        return self.store.record(browser_key=key, device_id="shared-ip-device",
                                 action=action, profile="default", detail=detail or {},
                                 event_id=event_id)

    def test_browser_identity_and_deduplication(self):
        self.assertTrue(self.record("browser-a", event_id="1"))
        self.assertFalse(self.record("browser-a", event_id="1"))
        self.assertTrue(self.record("browser-b", event_id="1"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM viewers"), [(2,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM activity_events"), [(2,)])

    def test_content_projection_and_search_redaction(self):
        self.record("a", "article_click", {"article_key": "article-1", "title": "News",
                                           "email": "private", "url": "https://example.com"})
        self.record("a", "search", {"title": "secret query", "query": "secret"})
        self.record("a", "voc_feedback", {"message": "private"})
        rows = dict(self.rows("SELECT action, detail_json FROM activity_events"))
        self.assertEqual(json.loads(rows["article_click"]),
                         {"article_key": "article-1", "title": "News"})
        self.assertEqual(json.loads(rows["search"]), {})
        self.assertEqual(json.loads(rows["voc_feedback"]), {})

    def test_legacy_snapshot_is_separate_and_idempotent(self):
        day = datetime.now(timezone.utc).date().isoformat()
        source = self.path.with_name("usage_tracker.json")
        payload = {"device": {"viewer_principal": "browser-a", "ip": "private",
                              "activity": {day: {"events": [
                                  {"action": "search", "timestamp": day+"T12:00:00",
                                   "detail": "secret"}]}}}}
        source.write_text(json.dumps(payload), encoding="utf-8")
        original = source.read_bytes()
        self.assertEqual(self.store.migrate_legacy(source), 1)
        self.assertEqual(self.store.migrate_legacy(source), 0)
        self.assertEqual(source.read_bytes(), original)
        self.record("browser-a")
        self.assertEqual(self.rows("SELECT identity_kind FROM viewers ORDER BY identity_kind"),
                         [("browser",), ("legacy_device",)])
        self.assertEqual(self.rows("SELECT occurred_at, detail_json FROM activity_events "
                                   "WHERE legacy_timestamp IS NOT NULL"), [(None, "{}")])

    def test_empty_first_boot_does_not_import_live_events_later(self):
        source = self.path.with_name("usage_tracker.json")
        self.assertEqual(self.store.migrate_legacy(source), 0)
        source.write_text("not valid JSON", encoding="utf-8")
        self.assertEqual(self.store.migrate_legacy(source), 0)

    def test_accepted_recommendation_batch_and_retry(self):
        event = {"event_id": "event-1", "action": "dossier_dwell",
                 "article_id": "article-1", "surface": "for_you",
                 "active_ms": 6300, "detail": {"title": "News"}}
        self.assertEqual(self.store.record_browser_batch("a", "default", [event]), 1)
        self.assertEqual(self.store.record_browser_batch("a", "default", [event]), 0)
        self.assertEqual(json.loads(self.rows("SELECT detail_json FROM activity_events")[0][0]),
                         {"article_id": "article-1", "surface": "for_you",
                          "title": "News", "active_ms": 6300})

    def test_activity_projection_and_follow_alias(self):
        self.record("a", "save_for_later", {"article_key": "article-1"})
        self.record("a", "workspace_visit", {"surface": "research", "query": "private"})
        self.record("a", "like", {"article_id": "article-1", "title": "News"})
        self.record("a", "export_generated", {"format": "ppt", "item_count": 2, "filename": "private"})
        values = {a: json.loads(d) for a, d in self.rows("SELECT action, detail_json FROM activity_events")}
        self.assertEqual(values["save_for_later"]["interaction"], "follow")
        self.assertEqual(values["workspace_visit"], {"surface": "research"})
        self.assertEqual(values["like"], {"article_id": "article-1", "title": "News"})
        self.assertEqual(values["export_generated"], {"format": "ppt", "item_count": 2})

    def test_engagement_overlap_idle_and_retry(self):
        now = datetime.now(timezone.utc)
        end = int(now.timestamp() * 1000)
        base = end - 20000
        rows = [
            {"start_ms": base, "end_ms": base+15000, "surface": "for_you", "state": "active",
             "article_id": "article-a", "title": "News"},
            {"start_ms": base+5000, "end_ms": base+20000, "surface": "research", "state": "active"},
            {"start_ms": base+15000, "end_ms": base+20000, "surface": "all_news", "state": "idle"},
        ]
        self.assertEqual(self.store.record_engagement("a", rows, now=now), 3)
        self.assertEqual(self.store.record_engagement("a", rows, now=now), 0)
        # Use a range containing every interval even if the test runs at midnight.
        with closing(sqlite3.connect(self.path)) as db:
            intervals = db.execute("SELECT start_ms,end_ms,surface,state,article_id,title "
                                   "FROM engagement_intervals").fetchall()
        summary = summarize_intervals(intervals, base, end)
        self.assertEqual(summary["active_ms"], 20000)
        self.assertEqual(summary["idle_ms"], 0)
        self.assertEqual(summary["workspace_ms"], {"for_you": 5000, "research": 15000})
        self.assertEqual(summary["articles"][0]["active_ms"], 5000)
        self.assertEqual(len(summary["sessions"]), 1)

    def test_engagement_bounds_and_privacy(self):
        now = datetime.now(timezone.utc)
        end = int(now.timestamp() * 1000)
        good = {"start_ms": end-1000, "end_ms": end, "state": "idle",
                "surface": "research", "article_id": "private", "title": "private"}
        self.assertEqual(self.store.record_engagement("a", [
            good, {**good, "start_ms": end-21000},
            {**good, "end_ms": end+3000}, {**good, "surface": "unknown"},
            {**good, "start_ms": end-301000, "end_ms": end-300000},
        ], now=now), 1)
        self.assertEqual(self.rows("SELECT article_id,title FROM engagement_intervals"), [("", "")])

    def test_ist_day_split_and_session_gap(self):
        lower, upper = day_bounds("2026-12-02")
        self.assertEqual(datetime.fromtimestamp(lower / 1000, timezone.utc).isoformat(),
                         "2026-12-01T18:30:00+00:00")
        rows = [(lower-5000, lower+5000, "for_you", "active", "a", "News"),
                (lower+5000, lower+10000, "for_you", "idle", "", ""),
                (lower+1900000, lower+1901000, "research", "active", "", ""),
                (upper-1000, upper+1000, "research", "active", "", "")]
        summary = summarize_intervals(rows, lower, upper)
        self.assertEqual(summary["active_ms"], 7000)
        self.assertEqual(summary["idle_ms"], 5000)
        self.assertEqual(len(summary["sessions"]), 3)

    def test_engagement_daily_summary_and_retention(self):
        lower, upper = day_bounds("2026-12-02")
        now = datetime.fromtimestamp((lower+20000)/1000, timezone.utc)
        row = {"start_ms": lower+1000, "end_ms": lower+11000, "surface": "for_you",
               "state": "active", "article_id": "article-a", "title": "News"}
        self.assertEqual(self.store.record_engagement("a", [row], now=now), 1)
        self.assertEqual(self.store.record_engagement("b", [row], now=now), 1)
        result = self.store.engagement_summary("2026-12-02")
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertEqual(len(result["viewers"]), 2)
        self.assertTrue(all(v["active_ms"] == 10000 for v in result["viewers"]))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE engagement_intervals SET start_ms=1,end_ms=2")
        self.store.initialize()
        self.assertEqual(self.rows("SELECT COUNT(*) FROM engagement_intervals"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM viewers"), [(0,)])

    def test_retention(self):
        self.record("a")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE activity_events SET recorded_day='2000-01-01'")
        self.store.initialize()
        self.assertEqual(self.rows("SELECT COUNT(*) FROM activity_events"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM viewers"), [(0,)])

    def test_wal_and_reopen(self):
        self.assertEqual(self.rows("PRAGMA journal_mode"), [("wal",)])
        self.record("a")
        other = ActivityStore(self.path)
        other.initialize()
        self.assertEqual(self.rows("SELECT COUNT(*) FROM activity_events"), [(1,)])


if __name__ == "__main__":
    unittest.main()
