import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from news_scrapper.intelligence_store import (
    BriefingPublicationRejected, IntelligenceStore, validate_scheduler_publication,
)


class PublicationGateTests(unittest.TestCase):
    def setUp(self):
        policy = patch.dict(os.environ, {"BRIEFING_PUBLISH_MIN_ARTICLES": "20",
                                         "BRIEFING_PUBLISH_MIN_BYTES": "102400"})
        policy.start()
        self.addCleanup(policy.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = IntelligenceStore(self.root / "intelligence.db")
        self.store.initialize()
        with sqlite3.connect(self.store.path) as db:
            db.execute("INSERT INTO intelligence_metadata VALUES('authoritative','test')")
        self.old = "briefing_2026-12-17_11-05-41.json"
        self.store.replace_briefing(self.old, self.articles(30))
        self.pending = self.root / "briefing_2026-12-18_07-17-02.json"

    def articles(self, count, padding=6000):
        return [{"title": f"Story {i}", "link": f"https://example.com/{i}",
                 "master_summary": "a" * padding} for i in range(count)]

    def publish(self, items):
        self.pending.write_text(json.dumps(items, indent=4), encoding="utf-8")
        os.utime(self.pending, ns=(2_000_000_000_000_000_000,) * 2)
        return self.store.publish_file(self.pending, cutoff_ns=2**63 - 1)

    def assert_rejected_unchanged(self, items):
        before = self.store.latest()
        with self.assertRaises(BriefingPublicationRejected):
            self.publish(items)
        self.assertEqual(self.store.latest(), before)
        self.assertEqual(len(self.store.list_briefings()), 1)
        self.assertTrue(self.pending.exists())

    def test_one_or_two_large_stories_never_pass(self):
        for count in (1, 2):
            with self.subTest(count=count):
                self.assert_rejected_unchanged(self.articles(count, padding=150000))

    def test_large_duplicate_payload_never_passes(self):
        self.assert_rejected_unchanged(self.articles(1) * 40)

    def test_enough_stories_but_too_small_is_rejected(self):
        self.assert_rejected_unchanged(self.articles(25, padding=0))

    def test_empty_run_cannot_prune_previous_history(self):
        self.assert_rejected_unchanged([])

    def test_healthy_edition_commits_with_normal_retention(self):
        result = self.publish(self.articles(25))
        self.assertTrue(result["changed"])
        self.assertEqual(self.store.latest()["filename"], self.pending.name)
        self.assertEqual(self.store.latest()["article_count"], 25)
        self.assertIsNone(self.store.metadata(self.old))
        self.assertTrue(self.store.health()["ok"])

    def test_threshold_boundaries_and_overrides(self):
        items = self.articles(20)
        validate_scheduler_publication(items, size=102400)
        with self.assertRaises(BriefingPublicationRejected):
            validate_scheduler_publication(items, size=102399)
        with patch.dict(os.environ, {"BRIEFING_PUBLISH_MIN_ARTICLES": "25"}):
            with self.assertRaises(BriefingPublicationRejected):
                validate_scheduler_publication(items)

    def test_invalid_policy_cannot_publish(self):
        for value in ("oops", "0", "-1"):
            with self.subTest(value=value), patch.dict(
                os.environ, {"BRIEFING_PUBLISH_MIN_ARTICLES": value}
            ):
                with self.assertRaises(ValueError):
                    self.publish(self.articles(25))
                self.assertEqual(self.store.latest()["filename"], self.old)

    def test_malformed_payload_cannot_publish(self):
        with self.assertRaises(ValueError):
            self.publish([{"link": "https://example.com/no-title"}])
        self.assertEqual(self.store.latest()["filename"], self.old)

    def test_admin_edits_remain_possible(self):
        self.store.replace_briefing(self.old, self.articles(1, padding=0))
        self.assertEqual(self.store.latest()["article_count"], 1)


if __name__ == "__main__":
    unittest.main()
