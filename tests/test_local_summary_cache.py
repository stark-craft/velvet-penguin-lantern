import os
import tempfile
import time
import unittest
from pathlib import Path

from news_scrapper.local_summary_cache import LocalSummaryCache, model_revision


class LocalSummaryCacheTests(unittest.TestCase):
    def test_success_survives_new_process_instance(self):
        with tempfile.TemporaryDirectory() as folder:
            a = LocalSummaryCache(folder, "model-a")
            a.put("ppt", "article body", {"num_beams": 2}, "A successful model summary.")
            b = LocalSummaryCache(folder, "model-a")
            self.assertEqual(b.get("ppt", "article body", {"num_beams": 2}), "A successful model summary.")
            self.assertEqual(b.hits, 1)
            self.assertIsNone(b.get("dynamic", "article body", {"num_beams": 2}))
            self.assertIsNone(b.get("ppt", "different body", {"num_beams": 2}))
            self.assertIsNone(b.get("ppt", "article body", {"num_beams": 4}))
            self.assertIsNone(LocalSummaryCache(folder, "model-b").get("ppt", "article body", {"num_beams": 2}))

    def test_invalid_corrupt_and_expired_entries_are_misses(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = LocalSummaryCache(folder, "model")
            cache.put("ppt", "short", {}, "")
            self.assertEqual(list(Path(folder).iterdir()), [])
            path = Path(folder) / (cache.key("ppt", "body", {}) + ".json")
            path.write_text("invalid json", encoding="utf-8")
            self.assertIsNone(cache.get("ppt", "body", {}))
            cache.put("ppt", "body", {}, "A valid generated summary.")
            old = time.time() - 8 * 86400
            os.utime(path, (old, old))
            self.assertIsNone(cache.get("ppt", "body", {}))
            LocalSummaryCache(folder, "model")
            self.assertFalse(path.exists())

    def test_capacity_and_disabled_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = LocalSummaryCache(folder, "model", max_items=2)
            for index in range(4):
                cache.put("dynamic", str(index), {}, "A valid generated summary.")
            self.assertEqual(len(list(Path(folder).glob("*.json"))), 2)
            disabled = LocalSummaryCache(folder, "model", max_items=0)
            self.assertIsNone(disabled.get("dynamic", "3", {}))

    def test_model_revision_changes_on_file_change(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            self.assertIsNone(model_revision(folder))
            path.write_text("one", encoding="utf-8")
            before = model_revision(folder)
            path.write_text("different length", encoding="utf-8")
            self.assertNotEqual(before, model_revision(folder))


if __name__ == "__main__":
    unittest.main()
