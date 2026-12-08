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

    def test_world_images_do_not_repeat_subject_or_photo(self):
        shared = "https://example.com/huang.jpg"
        a = self.news("Jensen Huang unveils AI software GPU", 99, 5)
        b = self.news("Nvidia GPU semiconductor processor", 98, 5)
        c = self.news("Open source compiler framework for developers", 90, 4)
        d = self.news("OLED display sensor semiconductor electronics", 88, 4)
        a["image_url"] = shared
        b["image_url"] = shared + "?width=1200"
        c["image_url"] = "https://example.com/compiler.jpg"
        d["image_url"] = "https://example.com/display.jpg"
        result = onboarding_options([a,b,c,d], NOW)
        images = [w["image"] for w in result["worlds"] if w["image"]]
        self.assertEqual(len(images), len({x.split("?")[0] for x in images}))
        nvidia = [w for w in result["worlds"] if "Jensen Huang" in w["headline"] or "Nvidia" in w["headline"]]
        self.assertLessEqual(len(nvidia), 1)
        software = next(w for w in result["worlds"] if w["id"] == "software")
        self.assertEqual(software["image"], c["image_url"])
        people = next(w for w in result["worlds"] if w["id"] == "people")
        self.assertEqual(people["image"], "")

    def test_story_options_deduplicate_image_variants(self):
        a = self.news("Software compiler programming", 92)
        b = self.news("Hardware processor memory chip", 91)
        a["image_url"] = "https://example.com/same.jpg?size=200"
        b["image_url"] = "https://example.com/same.jpg?size=500"
        stories = onboarding_options([a,b], NOW)["stories"]
        self.assertEqual(len(stories), 2)
        self.assertEqual(sum(bool(s["image_url"]) for s in stories), 1)

    def test_followed_and_related_stories_are_distinguished_and_unique(self):
        from news_scrapper.recommendation.interest_model import score_v2, stable_content_key
        anchor = self.news("Nvidia GPU semiconductor architecture accelerator", 40)
        related = self.news("Nvidia GPU semiconductor architecture accelerator research", 42)
        unrelated = [self.news("Market development " + str(i), 99-i, 5) for i in range(3)]
        saved = dict(anchor, article_key=stable_content_key(anchor), saved_at="2026-12-07T08:00:00+00:00")
        ranked, _ = score_v2([anchor, related, *unrelated], {}, [saved], now=NOW, adaptive=True)
        result = daily_intelligence(ranked, {}, "", NOW)
        follow = result["sections"]["following"]
        by_title = {x["title"]: x for x in follow}
        self.assertEqual(by_title[anchor["title"]]["briefing_follow"]["kind"], "following")
        context = by_title[related["title"]]["briefing_follow"]
        self.assertEqual(context["kind"], "related")
        self.assertEqual(context["anchor_title"], anchor["title"])
        self.assertTrue(context["published_after_follow"])
        ids = [article_id(x) for rows in result["sections"].values() for x in rows]
        self.assertEqual(len(ids), len(set(ids)))

    def test_followed_trending_story_keeps_its_tag(self):
        anchor = self.news("Followed headline", 99, 8)
        anchor["recommendation"]["follow_context"] = {"kind": "following", "anchor_title": anchor["title"]}
        result = daily_intelligence([anchor], {}, "", NOW)
        self.assertEqual(result["sections"]["trending"][0]["briefing_follow"]["kind"], "following")
        self.assertFalse(result["sections"]["following"])
        paused = daily_intelligence([anchor], {"personalization_paused": True}, "", NOW)
        self.assertNotIn("briefing_follow", paused["sections"]["trending"][0])

    def test_unfollow_no_longer_produces_direct_follow_context(self):
        from news_scrapper.recommendation.interest_model import score_v2
        item = self.news("Nvidia GPU semiconductor architecture", 45)
        ranked, _ = score_v2([item], {}, [], now=NOW, adaptive=True)
        self.assertNotIn("follow_context", ranked[0]["recommendation"])
        result = daily_intelligence(ranked, {}, "", NOW)
        self.assertFalse(result["sections"]["following"])
