import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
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
