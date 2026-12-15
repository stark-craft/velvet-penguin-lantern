import datetime as dt
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from news_scrapper.activity_store import ActivityStore
from news_scrapper.recommendation.preferences import ViewerRepository
from news_scrapper.recommendation.service import RecommendationService
from news_scrapper.recommendation.reading_signals import reading_signals
from news_scrapper.recommendation.interest_model import stable_content_key
from news_scrapper.recommendation.candidates import article_id
from news_scrapper.recommendation.interest_model import (
    score_v2, features, diversify_v2, build_profile, decay
)

NOW=dt.datetime(2026,12,2,12,tzinfo=dt.timezone.utc)
def item(title,source="Source",**kwargs):
    return {"title":title,"link":"https://example.test/"+title.replace(" ","-"),
            "date":NOW.isoformat(),"source":source,"signal_score":60,**kwargs}
def event(article,action="dossier_dwell",days=0,ms=25000):
    return {"article_id":article_id(article),"action":action,
            "occurred_at":(NOW-dt.timedelta(days=days)).isoformat(),"active_ms":ms,
            "detail":{"title":article["title"]}}

class ForYouV2Tests(unittest.TestCase):
    def setUp(self):
        self.ai=item("OpenAI releases an LLM")
        self.chip=item("Nvidia semiconductor GPU")
        self.other=item("A chair and a trail")
        self.articles=[self.ai,self.chip,self.other]

    def rank(self,state=None,saved=None,timing=None):
        return score_v2(self.articles,state or {},saved or [],now=NOW,timing_rows=timing)[0]

    def test_adaptive_profile_learned_topics_private_and_not_explicit(self):
        articles = [item("AI model LLM release " + str(i)) for i in range(5)]
        state = {"preferences": {"topics": ["semiconductors"]},
                 "events": [event(a, "source_open", days=i % 2) for i, a in enumerate(articles)]}
        _, diagnostics = score_v2(articles, state, [], now=NOW, adaptive=True)
        ids = [row["id"] for row in diagnostics["learned_topics"]]
        self.assertIn("ai_models", ids)
        self.assertNotIn("semiconductors", ids)
        self.assertTrue(all(0 <= row["affinity"] <= 1 for row in diagnostics["learned_topics"]))
        _, paused = score_v2(articles, {**state, "personalization_paused": True}, [], now=NOW, adaptive=True)
        self.assertEqual(paused["learned_topics"], [])
        _, fresh = score_v2(articles, {"preferences": state["preferences"]}, [], now=NOW, adaptive=True)
        self.assertEqual(fresh["learned_topics"], [])

    def test_word_boundaries(self):
        self.assertNotIn("ai_models",features("a chair on a trail")[0])
        self.assertIn("ai_models",features("an AI model".casefold())[0])

    def test_explicit_personalization(self):
        self.assertEqual(self.rank({"preferences":{"topics":["ai_models"]}})[0]["title"],self.ai["title"])
        self.assertEqual(self.rank({"preferences":{"topics":["semiconductors"]}})[0]["title"],self.chip["title"])

    def test_pause_excludes_saved_and_reactions(self):
        baseline=self.rank({"personalization_paused":True})
        state={"personalization_paused":True,"preferences":{"topics":["ai_models"]},
               "reaction_events":{article_id(self.ai):{"reaction":"like","updated_at":NOW.isoformat()}}}
        self.assertEqual(baseline,self.rank(state,[self.ai]))

    def test_latest_reaction_and_neutral(self):
        rid=article_id(self.ai)
        state={"reaction_events":{rid:{"reaction":"dislike","updated_at":NOW.isoformat()}}}
        disliked=self.rank(state)
        self.assertEqual(disliked[-1]["title"],self.ai["title"])
        state["reaction_events"]={}
        self.assertFalse(any(i["recommendation"]["direct_dislike"] for i in self.rank(state)))

    def test_repeated_dwell_does_not_multiply(self):
        e=event(self.ai)
        self.assertEqual(self.rank({"events":[e]}),self.rank({"events":[e]*100}))

    def test_timing_replaces_same_day_dwell(self):
        e=event(self.ai,ms=25000)
        timing=[{"article_id":article_id(self.ai),"day":NOW.date().isoformat(),"active_ms":25000}]
        self.assertEqual(self.rank({"events":[e]}),self.rank({"events":[e]},timing=timing))

    def test_old_signals_decay_and_expire(self):
        self.assertGreater(decay(NOW-dt.timedelta(days=1),NOW),decay(NOW-dt.timedelta(days=20),NOW))
        self.assertEqual(self.rank({"events":[event(self.ai,days=40)]}),self.rank())

    def test_search_disabled(self):
        e=event(self.ai,"search_intent")
        e["detail"]["topics"]=["ai_models"]
        self.assertEqual(self.rank({"preferences":{"remember_search_history":False},"events":[e]}),
                         self.rank({"preferences":{"remember_search_history":False}}))

    def test_paused_events_not_learned(self):
        e=event(self.ai)
        e["personalization_eligible"]=False
        self.assertEqual(self.rank({"events":[e]}),self.rank())

    def test_semantic_fallback(self):
        state={"events":[event(self.ai)]}
        with patch("news_scrapper.recommendation.interest_model.semantic_scores",return_value=None):
            rows,diag=score_v2(self.articles,state,[],now=NOW,semantic_enabled=True)
        self.assertEqual(rows,self.rank(state))
        self.assertFalse(diag["semantic_used"])

    def test_saved_store_key_matches_briefing(self):
        saved={**self.ai,"article_key":stable_content_key(self.ai),"saved_at":NOW.isoformat()}
        rows=self.rank(saved=[saved])
        match=next(i for i in rows if i["title"]==self.ai["title"])
        self.assertIn("saved_follow_up",match["recommendation"]["reason_codes"])

    def test_timing_is_viewer_scoped_and_overlap_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            store=ActivityStore(Path(directory)/"analytics.db")
            store.initialize()
            now=dt.datetime.now(dt.timezone.utc).replace(hour=12,minute=0,second=0,microsecond=0)
            end=int(now.timestamp()*1000)
            aid=article_id(self.ai)
            base={"start_ms":end-16000,"end_ms":end-1000,"surface":"for_you",
                  "state":"active","article_id":aid}
            store.record_engagement("a",[base,{**base,"start_ms":end-12000}],now=now)
            store.record_engagement("b",[base],now=now)
            signals=reading_signals(store,"a",{},self.articles,now)
            self.assertEqual(sum(x["active_ms"] for x in signals),15000)
            self.assertEqual(reading_signals(store,"unknown",{},self.articles,now),[])
            self.assertEqual(reading_signals(store,"a",{"personalization_paused":True},self.articles,now),[])

    def test_opened_indicator_is_viewer_scoped_and_not_an_impression(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ViewerRepository(Path(directory))
            service = RecommendationService(repo, ranking_v2=True)
            original_read = repo.read
            opened = {"events": [
                event(self.ai, "dossier_open", ms=0),
                event(self.chip, "impression"),
                {**event(self.other, "source_open"), "personalization_eligible": False},
            ]}
            def viewer_state(key):
                state = original_read(key)
                return {**state, **opened} if key == "a" else state
            with patch.object(repo, "read", side_effect=viewer_state):
                first = service.build_feed("a", self.articles, [], limit=1)
                second = service.build_feed("a", self.articles, [], cursor=first["cursor"], limit=2)
                rows = first["items"] + second["items"]
                self.assertEqual({article_id(row) for row in rows if row["viewer_opened"]},
                                 {article_id(self.ai)})
                other = service.build_feed("b", self.articles, [], limit=3)
                self.assertFalse(any(row["viewer_opened"] for row in other["items"]))
                opened["personalization_paused"] = True
                paused = service.build_feed("a", self.articles, [], limit=3)
                self.assertFalse(any(row["viewer_opened"] for row in paused["items"]))

    def test_snapshot_and_privacy_invalidation(self):
        with tempfile.TemporaryDirectory() as directory:
            repo=ViewerRepository(Path(directory))
            service=RecommendationService(repo,ranking_v2=True)
            repo.update_preferences("a",{"topics":["ai_models"]})
            first=service.build_feed("a",self.articles,[],limit=1)
            self.assertEqual(first["ranking_version"],"for-you-v2")
            cursor=first["cursor"]
            second=service.build_feed("a",self.articles,[],cursor=cursor,limit=1)
            self.assertNotEqual(first["items"][0]["article_id"],second["items"][0]["article_id"])
            repo.pause("a",True)
            paused=service.build_feed("a",self.articles,[],cursor=cursor,limit=1)
            self.assertTrue(paused["cursor_reset"])
            self.assertEqual(paused["mode"],"paused")
            self.assertFalse(paused["diagnostics"]["semantic_used"])

    def test_research_artifacts_require_explicit_opt_in_across_pages_and_daily(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ViewerRepository(Path(directory))
            service = RecommendationService(repo, ranking_v2=True)
            kinds = ("repository", "paper", "model", "dataset", "patent")
            artifacts = [item("AI research " + kind, content_type=kind,
                              artifact_id=kind, emerging_signal=True) for kind in kinds]
            articles = self.articles + artifacts
            repo.update_preferences("a", {"topics": ["ai_models"], "outcomes": ["research"],
                                           "source_families": ["research"]})
            self.assertIs(repo.read("a")["preferences"]["show_research_artifacts"], False)
            first = service.build_feed("a", articles, [], adaptive=True, limit=50)
            self.assertEqual(first["total"], len(self.articles))
            self.assertTrue(all(row.get("content_type", "news") == "news" for row in first["items"]))
            self.assertTrue(all(row.get("content_type", "news") == "news"
                                for section in first["daily_intelligence"]["sections"].values() for row in section))
            repo.update_preferences("a", {"show_research_artifacts": True})
            repo.update_preferences("a", {"surprise_me": False})
            self.assertIs(repo.read("a")["preferences"]["show_research_artifacts"], True)
            enabled = service.build_feed("a", articles, [], adaptive=True, limit=1)
            self.assertEqual(enabled["total"], len(articles))
            self.assertTrue(enabled["cursor"])
            rest = service.build_feed("a", articles, [], adaptive=True, cursor=enabled["cursor"], limit=50)
            self.assertEqual({row.get("content_type") for row in enabled["items"] + rest["items"]
                              if row.get("artifact_id")}, set(kinds))
            self.assertIs(repo.read("b")["preferences"]["show_research_artifacts"], False)
            repo.update_preferences("a", {"show_research_artifacts": False})
            disabled = service.build_feed("a", articles, [], adaptive=True, cursor=enabled["cursor"], limit=50)
            self.assertTrue(disabled["cursor_reset"])
            self.assertEqual(disabled["total"], len(self.articles))
            self.assertTrue(all(not row.get("artifact_id") for row in disabled["items"]))
            self.assertTrue(all(not row.get("artifact_id")
                                for section in disabled["daily_intelligence"]["sections"].values() for row in section))

    def test_hidden_state_and_restore(self):
        state={"events":[event(self.ai,"hide")]}
        hidden={**self.ai,"hidden_at":NOW.isoformat()}
        rows,_=score_v2(self.articles,state,[],now=NOW,hidden_items=[hidden])
        restored,_=score_v2(self.articles,state,[],now=NOW,hidden_items=[])
        baseline,_=score_v2(self.articles,{},[],now=NOW,hidden_items=[])
        self.assertEqual(restored,baseline)
        before=next(i for i in rows if i["title"]==self.ai["title"])
        after=next(i for i in restored if i["title"]==self.ai["title"])
        self.assertLess(before["recommendation"]["score"],after["recommendation"]["score"])

    def test_diversity_keeps_all_and_zero_exploration(self):
        ranked=self.rank()
        result=diversify_v2(ranked,0)
        self.assertEqual(len(result),len(self.articles))
        self.assertFalse(any(i["recommendation"]["exploration_slot"] for i in result))

if __name__=="__main__":
    unittest.main()
