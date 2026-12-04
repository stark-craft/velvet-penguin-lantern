"""Samsung hero exception and opt-in English projection regression tests."""
import json
import tempfile
import unittest
from pathlib import Path

from news_scrapper.newsroom_visibility import general_news_items
from news_scrapper.samsung_internal_feed import (
    all_news_hero_eligible, build_samsung_internal_feed,
    distinct_source_count, project_english_card,
)


def story(n):
    return {
        "title": "Samsung announces new Galaxy devices",
        "source": "Samsung Newsroom Germany",
        "link": "https://news.samsung.com/de/galaxy",
        "source_count": n,
        "sources": [
            {"name": "Samsung Newsroom Germany", "link": "https://news.samsung.com/de/galaxy"},
            {"name": "Samsung India Newsroom", "link": "https://news.samsung.com/in/samsung-announces-new-galaxy-devices",
             "title": "Samsung announces new Galaxy devices in India"},
            *[{"name": f"Publisher {i}", "link": f"https://publisher{i}.example/galaxy"} for i in range(n - 2)]
        ],
        "summary_lead": "Samsung has announced new devices for customers.",
        "share_id": "a" * 32,
        "date": "2026-12-04",
    }


class SamsungHeroEnglishTests(unittest.TestCase):
    def test_strict_threshold_and_existing_general_visibility(self):
        ten, eleven = story(10), story(11)
        self.assertEqual(distinct_source_count(ten), 10)
        self.assertFalse(all_news_hero_eligible(ten))
        self.assertTrue(all_news_hero_eligible(eleven))
        self.assertEqual(general_news_items([ten, eleven]), [])
        ten["source_count"] = 99
        ten["sources"].append(dict(ten["sources"][0]))
        self.assertFalse(all_news_hero_eligible(ten))
        self.assertTrue(all_news_hero_eligible({"source": "Independent Tech Press", "title": "Samsung chip demand"}))
        self.assertFalse(all_news_hero_eligible({"source": "Sampark", "title": "Internal news", "source_count": 20}))

    def test_english_india_presentation_keeps_identity_and_sources(self):
        item = story(8)
        item["title"] = "Neue Galaxy Geräte"
        original = json.dumps(item, sort_keys=True)
        projected = project_english_card(item, "local")
        self.assertEqual(projected["source"], "Samsung India Newsroom")
        self.assertEqual(projected["title"], "Samsung announces new Galaxy devices in India")
        self.assertEqual(projected["link"], item["sources"][1]["link"])
        self.assertEqual(projected["canonical_link"], item["link"])
        self.assertEqual(projected["share_id"], item["share_id"])
        self.assertEqual(projected["sources"], item["sources"])
        self.assertEqual(json.dumps(item, sort_keys=True), original)

    def test_global_selects_english_edition_and_skips_foreign_only(self):
        item = story(8)
        item["sources"][1] = {"name": "Samsung Newsroom United Kingdom",
                               "link": "https://news.samsung.com/uk/samsung-announces-new-galaxy-devices"}
        item["title"] = "Neue Geräte für alle"
        projected = project_english_card(item, "global")
        self.assertEqual(projected["source"], "Samsung Newsroom United Kingdom")
        self.assertEqual(projected["title"], "Samsung announces new galaxy devices")
        foreign = {"source": "Samsung Newsroom Türkiye", "title": "Yeni cihazlar",
                   "link": "https://news.samsung.com/tr/yeni-cihazlar"}
        self.assertIsNone(project_english_card(foreign, "global"))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "briefing_2026-12-04_08-40-44.json"
            path.write_text(json.dumps([item, foreign]), encoding="utf-8")
            legacy = build_samsung_internal_feed([path], limit=None)
            english = build_samsung_internal_feed([path], limit=None, english_only=True)
            self.assertEqual(len(legacy["global"]), 2)
            self.assertEqual(len(english["global"]), 1)
            self.assertEqual(english["global"][0]["source"], "Samsung Newsroom United Kingdom")


if __name__ == "__main__":
    unittest.main()
