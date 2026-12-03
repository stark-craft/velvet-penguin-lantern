import json
import os
from pathlib import Path
import tempfile
import unittest

from news_scrapper.intelligence_store import IntelligenceStore


class IntelligenceStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.history = self.root / "history"
        self.history.mkdir()
        self.store = IntelligenceStore(self.root / "intelligence.db")
        self.one = {"title": "One", "link": "https://example.com/one", "article_id": "legacy-one"}
        self.two = {"title": "Two", "link": "https://example.com/two"}

    def tearDown(self):
        self.temp.cleanup()

    def write(self, n, items, mtime):
        path = self.history / f"briefing_2026-12-{n:02d}_12-00-00.json"
        path.write_text(json.dumps(items), encoding="utf-8")
        os.utime(path, (mtime, mtime))
        return path

    def test_migration_preserves_order_payload_and_ids(self):
        first = self.write(1, [self.one, self.two, self.one], 100)
        second = self.write(2, [{**self.one, "summary": "updated"}], 200)
        report = self.store.sync_directory(self.history)
        self.assertEqual(report["occurrences"], 4)
        self.assertEqual(report["errors"], [])
        items = self.store.read_briefing(first.name)
        self.assertEqual(items[0]["share_id"], items[2]["share_id"])
        self.assertNotEqual(items[0]["share_id"], items[1]["share_id"])
        self.assertEqual(items[0]["article_id"], "legacy-one")
        latest = self.store.latest()
        self.assertEqual(latest["filename"], second.name)
        self.assertEqual(latest["articles"][0]["share_id"], items[0]["share_id"])
        self.assertEqual(self.store.resolve_share_id(items[0]["share_id"])["summary"], "updated")
        self.assertTrue(self.store.audit(self.history)["ok"])
        restarted = IntelligenceStore(self.store.path)
        self.assertEqual(restarted.sync_directory(self.history)["changed"], 0)
        self.assertEqual(restarted.read_briefing(first.name), items)

    def test_revised_briefing_does_not_modify_history(self):
        old = self.write(1, [self.one], 100)
        current = self.write(2, [self.one, self.two], 200)
        self.store.sync_directory(self.history)
        self.write(2, [self.two], 210)
        self.store.import_file(current)
        self.assertEqual(self.store.read_briefing(old.name, with_ids=False), [self.one])
        self.assertEqual(self.store.read_briefing(current.name, with_ids=False), [self.two])
        self.assertTrue(self.store.audit(self.history)["ok"])

    def test_expiry_keeps_referenced_versions_and_stable_identity(self):
        first = self.write(1, [self.one, self.two], 100)
        self.write(2, [self.one], 200)
        self.store.sync_directory(self.history)
        a,b = self.store.read_briefing(first.name)
        self.assertEqual(self.store.prune_expired(150 * 10**9), 1)
        first.unlink()
        self.assertIsNone(self.store.resolve_share_id(b["share_id"]))
        self.assertIsNotNone(self.store.resolve_share_id(a["share_id"]))
        self.assertTrue(self.store.audit(self.history)["ok"])
        third = self.write(3, [self.two], 300)
        self.store.import_file(third)
        self.assertEqual(self.store.read_briefing(third.name)[0]["share_id"], b["share_id"])

    def test_runtime_sync_reimports_changed_file_and_skips_unchanged(self):
        self.write(1, [self.one], 100)
        self.write(2, [self.two], 200)
        self.store.sync_directory(self.history)
        self.assertEqual(self.store.sync_directory(self.history, verify_all=False)["changed"], 0)
        self.write(2, [self.one, self.two], 210)
        self.assertEqual(self.store.sync_directory(self.history, verify_all=False)["changed"], 1)
        self.assertTrue(self.store.audit(self.history)["ok"])

    def test_bad_file_cannot_replace_previous_valid_snapshot(self):
        path = self.write(1, [self.one], 100)
        self.store.import_file(path)
        path.write_text("{bad json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.import_file(path)
        self.assertEqual(self.store.latest()["articles"][0]["title"], "One")
        self.assertFalse(self.store.audit(self.history)["ok"])

    def test_distinct_urls_not_merged_by_title(self):
        path = self.write(1, [self.one, {**self.one, "link": "https://example.com/ONE"}], 100)
        self.store.import_file(path)
        first, second = self.store.read_briefing(path.name)
        self.assertNotEqual(first["share_id"], second["share_id"])

    def test_empty_revised_briefing_retains_previous_latest(self):
        old = self.write(1, [self.one], 100)
        self.write(2, [], 200)
        self.store.sync_directory(self.history)
        self.assertEqual(self.store.latest()["filename"], old.name)
        self.assertEqual(self.store.prune_expired(300 * 10**9), 1)
        self.assertEqual(self.store.latest()["filename"], old.name)


if __name__ == "__main__":
    unittest.main()
