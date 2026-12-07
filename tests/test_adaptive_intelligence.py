import datetime as dt
import unittest

from news_scrapper.recommendation.adaptive import (
    adapt_artifact, daily_intelligence, onboarding_options, onboarding_profile,
    unified_candidates, adaptive_affinity,
)
from news_scrapper.recommendation.candidates import article_id

NOW = dt.datetime(2026, 12, 7, 10, tzinfo=dt.timezone.utc)

class AdaptiveIntelligenceTests(unittest.TestCase):
    def news(self, title, score, coverage=1, reasons=()):
        return {"title": title, "url": "https://example.com/" + title.replace(" ", "-"),
                "date": "2026-12-07T09:00:00+00:00", "signal_score": score,
                "source_count": coverage, "recommendation": {"reason_codes": list(reasons)}}

    def test_trending_independent_of_personal_order_and_unique(self):
        preferred = self.news("Software engineering", 30)
        global_story = self.news("Semiconductor market", 99, 5)
        follow = self.news("Saved story update", 50, reasons=["saved_follow_up"])
        result = daily_intelligence([preferred, follow, global_story], {}, "", NOW)
        self.assertEqual(result["sections"]["trending"][0]["title"], global_story["title"])
        all_ids = [article_id(i) for section in result["sections"].values() for i in section]
        self.assertEqual(len(set(all_ids)), len(all_ids))

    def test_pause_does_not_show_personal_or_following(self):
        item = self.news("Software engineering", 70, reasons=["saved_follow_up"])
        result = daily_intelligence([item], {"personalization_paused": True}, "", NOW)
        self.assertFalse(result["sections"]["personal"])
        self.assertFalse(result["sections"]["following"])
        self.assertTrue(result["sections"]["trending"])

    def test_research_identity_and_safety(self):
        raw = {"kind": "model", "id": "org/model", "title": "New AI model", "summary": "Research model",
               "url": "https://huggingface.co/org/model", "published_at": NOW.isoformat(),
               "metrics": {"downloads": 100}, "momentum": 40}
        result = adapt_artifact(raw, NOW)
        self.assertTrue(result["emerging_signal"])
        self.assertEqual(result["content_type"], "model")
        self.assertEqual(result["source_count"], 1)
        self.assertIsNone(adapt_artifact(dict(raw, starter_snapshot=True), NOW))
        self.assertIsNone(adapt_artifact(dict(raw, title="Leaked proprietary model"), NOW))
        self.assertIsNone(adapt_artifact(dict(raw, url="javascript:alert(1)"), NOW))
        self.assertEqual(len(unified_candidates([{"url": raw["url"]}], [result])), 1)

    def test_onboarding_is_server_derived_and_role_fades(self):
        article = self.news("AI model for software engineering", 80)
        profile = onboarding_profile(["software"], [article_id(article)], [article])
        self.assertIn("ai_models", profile["onboarding_topics"])
        self.assertTrue(onboarding_options([article], NOW)["stories"])
        early = adaptive_affinity(article, profile, ["ai_models"], [], "tech_press", 0)[0]
        late = adaptive_affinity(article, profile, ["ai_models"], [], "tech_press", 1)[0]
        self.assertGreater(early, late)
        with self.assertRaises(ValueError):
            onboarding_profile([], ["not-server-visible"], [article])
        self.assertEqual(onboarding_profile([], [], [article])["onboarding_topics"], [])

    def test_daily_missed_is_not_displaced_by_personal_selection(self):
        articles = [self.news("Article " + str(i), 95-i, 4) for i in range(10)]
        result = daily_intelligence(articles, {}, "2026-12-07T08:00:00+00:00", NOW)
        self.assertEqual(len(result["sections"]["missed"]), 3)
        self.assertEqual(len(result["sections"]["personal"]), 4)
        self.assertTrue(all(x.get("briefing_read_state") == "not_recorded" for x in result["sections"]["missed"]))
