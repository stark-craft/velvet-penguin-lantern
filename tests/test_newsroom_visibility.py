"""Regional newsroom visibility is a read-time policy, not archive deletion."""
import json
import tempfile
import unittest
from pathlib import Path

from news_scrapper.newsroom_visibility import general_news_items, is_regional_newsroom_only
from news_scrapper.samsung_internal_feed import build_samsung_internal_feed


class NewsroomVisibilityTests(unittest.TestCase):
    def test_every_new_country_and_regional_source_is_restricted(self):
        sites_path = Path(__file__).resolve().parents[1] / "news_scrapper" / "config" / "sites.json"
        sites = json.loads(sites_path.read_text(encoding="utf-8"))
        restricted = [
            site for site in sites
            if site.get("samsung_official_newsroom")
            and site.get("newsroom_type") in {"country", "regional"}
            and site["id"].startswith("samsung-newsroom-")
        ]
        self.assertEqual(len(restricted), 45)
        for site in restricted:
            for item in (
                {"source_id": site["id"]},
                {"source": site["name"]},
                {"link": site["url"].rstrip("/") + "/example-story"},
                {"sources": [{"name": site["name"]}]},
                {"source_ids": [site["id"]]},
            ):
                with self.subTest(item=item):
                    self.assertTrue(is_regional_newsroom_only(item))

    def test_general_sources_and_original_india_edition_remain_visible(self):
        items = [
            {"source": "Samsung Newsroom", "link": "https://news.samsung.com/global/example"},
            {"source": "Samsung India Newsroom", "link": "https://news.samsung.com/in/example",
             "samsung_official_newsroom": True, "newsroom_type": "country",
             "newsroom_country": "IN", "newsroom_language": "en"},
            {"source": "Samsung Semiconductor Newsroom"},
            {"source": "SamMobile"},
            {"source": "Independent Tech Press", "link": "https://example.com/fr/example"},
            {"source": "Independent Tech Press", "link": "https://news.samsung.com.example.com/fr/example"},
        ]
        self.assertEqual(general_news_items(items), items)

    def test_mixed_cluster_does_not_leak_regional_source(self):
        mixed = {"title": "Shared event", "source": "Independent Tech Press",
                 "sources": [{"name": "Samsung Newsroom France"}]}
        ordinary = {"title": "Regular technology story", "source": "Independent Tech Press"}
        original = [mixed, ordinary]
        self.assertEqual(general_news_items(original), [ordinary])
        self.assertEqual(original, [mixed, ordinary])

    def test_samsung_reader_retains_restricted_articles(self):
        regional = {"title": "Regional announcement", "source": "Samsung Newsroom France",
                    "link": "https://news.samsung.com/fr/example"}
        legacy = {"title": "Metadata-only article", "source_id": "samsung-newsroom-de",
                  "link": "https://news.samsung.com/de/example"}
        india = {"title": "Hindi edition", "source": "Samsung India Newsroom (Hindi)",
                 "link": "https://news.samsung.com/bharat/example"}
        items = [regional, legacy, india]
        with tempfile.TemporaryDirectory() as root:
            archive = Path(root) / "briefing_2026-11-30_10-00-00.json"
            archive.write_text(json.dumps(items), encoding="utf-8")
            before = archive.read_bytes()
            projected = build_samsung_internal_feed([archive], limit=None)
            self.assertEqual({x["title"] for x in projected["global"]},
                             {regional["title"], legacy["title"]})
            self.assertEqual([x["title"] for x in projected["local"]], [india["title"]])
            self.assertEqual(general_news_items(items), [])
            self.assertEqual(archive.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
