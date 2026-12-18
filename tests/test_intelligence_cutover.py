import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from news_scrapper.intelligence_store import IntelligenceStore
from news_scrapper.briefing_repository import BriefingRepository
from news_scrapper.recommendation.candidates import article_id, collect_candidates
from news_scrapper.samsung_internal_feed import build_samsung_internal_feed
from news_scrapper.archive_projection import project_archive_reader


class IntelligenceCutoverTests(unittest.TestCase):
    def setUp(self):
        # These lifecycle fixtures intentionally publish one tiny article.
        policy = patch.dict(os.environ, {"BRIEFING_PUBLISH_MIN_ARTICLES": "1",
                                         "BRIEFING_PUBLISH_MIN_BYTES": "1"})
        policy.start()
        self.addCleanup(policy.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.history = self.root / "history"
        self.history.mkdir()
        self.store = IntelligenceStore(self.root / "intelligence.db")
        self.a = {"title":"AI model", "link":"https://example.com/ai",
                  "article_id":"old-id", "summary":"AI technology"}
        self.b = {"title":"Samsung introduces display", "link":"https://example.com/samsung",
                  "source":"Samsung Newsroom", "summary":"Samsung display"}
        self.first = self.write(self.history, 1, [self.a, self.b], 100)
        self.second = self.write(self.history, 2, [self.a], 200)
        self.store.sync_directory(self.history)
        self.repo = BriefingRepository(self.store, self.history, authoritative=True)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, directory, day, items, mtime):
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"briefing_2026-12-{day:02d}_12-00-00.json"
        path.write_text(json.dumps(items), encoding="utf-8")
        os.utime(path, (mtime,mtime))
        return path

    def activate(self):
        self.assertTrue(self.store.activate(self.history)["ok"])

    def test_gate_rejects_incomplete_migration(self):
        self.first.write_text("[]", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.store.activate(self.history)
        self.assertFalse(self.store.is_authoritative())

    def test_sqlite_reader_ignores_frozen_or_missing_json(self):
        self.activate()
        old = self.store.read_briefing(self.first.name)
        self.first.unlink()
        self.second.write_text("invalid JSON",encoding="utf-8")
        self.assertEqual(self.repo.read(str(self.first)),old)
        self.assertEqual(self.repo.latest(),str(self.second.resolve()))
        self.assertEqual(len(self.repo.files()),2)
        self.assertTrue(self.store.health()["ok"])
        with self.assertRaises(RuntimeError):
            self.store.sync_directory(self.history)

    def test_identity_unchanged_for_personalization(self):
        self.activate()
        before = collect_candidates([self.a,self.b])
        after = collect_candidates(self.repo.read(str(self.first)))
        self.assertEqual([article_id(x) for x in before],[article_id(x) for x in after])
        for prior,current in zip(before,after):
            self.assertEqual(prior,{k:v for k,v in current.items() if k!="share_id"})
        self.assertEqual(self.repo.read(str(self.first))[0]["article_id"],"old-id")
        self.assertEqual(project_archive_reader(after[0])["share_id"],after[0]["share_id"])

    def test_publish_retention_and_stable_random_identity(self):
        self.activate()
        share_id = self.repo.read(str(self.first))[0]["share_id"]
        pending = self.write(self.root/"pending",3,[{**self.a,"summary":"new summary"}],300)
        self.store.publish_file(pending,cutoff_ns=150*10**9)
        self.assertFalse(self.repo.exists(str(self.first)))
        self.assertTrue(self.first.exists())  # frozen backup untouched
        self.assertEqual(self.repo.read(self.repo.latest())[0]["share_id"],share_id)
        self.assertEqual(self.store.health()["briefings"],2)
        self.assertTrue(pending.exists()) # caller cleans only after successful commit

    def test_failed_publication_is_not_visible(self):
        self.activate()
        pending = self.write(self.root/"pending",3,[{"link":"https://example.com/bad"}],300)
        with self.assertRaises(ValueError):
            self.store.publish_file(pending,cutoff_ns=999*10**9)
        self.assertEqual(self.repo.latest(),str(self.second.resolve()))
        self.assertEqual(self.store.health()["briefings"],2)
        self.assertTrue(pending.exists())

    def test_admin_update_and_signature_invalidation(self):
        self.activate()
        sig = self.repo.signatures(self.repo.files())
        self.store.replace_briefing(self.second.name,[self.b])
        self.assertNotEqual(sig,self.repo.signatures(self.repo.files()))
        self.assertEqual(self.repo.read(str(self.second))[0]["title"],self.b["title"])
        self.assertEqual(json.loads(self.second.read_text(encoding="utf-8")),[self.a])
        self.assertEqual(self.repo.read(str(self.first))[0]["title"],self.a["title"])
        self.assertTrue(self.store.health()["ok"])

    def test_read_snapshot_survives_concurrent_publication(self):
        self.activate()
        pending = self.write(self.root/"pending",3,[self.b],300)
        with self.repo.read_scope():
            self.assertEqual(self.repo.latest(),str(self.second.resolve()))
            with ThreadPoolExecutor(max_workers=1) as executor:
                executor.submit(self.store.publish_file,pending,cutoff_ns=150*10**9).result(timeout=10)
            self.assertEqual(self.repo.latest(),str(self.second.resolve()))
            self.assertTrue(self.repo.exists(str(self.first)))
        self.assertFalse(self.repo.exists(str(self.first)))
        self.assertEqual(Path(self.repo.latest()).name,pending.name)

    def test_samsung_projection_parity_and_cache(self):
        self.activate()
        disk = build_samsung_internal_feed([self.first,self.second],limit=None)
        files = self.repo.files()
        with self.repo.read_scope():
            db = build_samsung_internal_feed(files,limit=None,read_payload=self.repo.read,
                                             signatures=self.repo.signatures(files))
        for channel in ("global","local","sampark"):
            self.assertEqual(disk[channel],[{k:v for k,v in x.items() if k!="share_id"} for x in db[channel]])
        self.assertEqual(disk["counts"],db["counts"])

    def test_export_validates_exact_snapshot(self):
        self.activate()
        self.store.replace_briefing(self.second.name,[self.b])
        export = self.root/"export"
        self.assertTrue(self.store.export_json(export)["ok"])
        self.assertEqual(json.loads((export/self.second.name).read_text(encoding="utf-8")),[self.b])
        with self.assertRaises(FileExistsError):
            self.store.export_json(export)


if __name__ == "__main__":
    unittest.main()
