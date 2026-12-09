import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path

from news_scrapper.activity_store import ActivityStore, digest
from news_scrapper.analytics_reporting import report, date_range
from news_scrapper.engagement_time import IST, day_bounds


class AnalyticsReportingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = ActivityStore(Path(self.tmp.name) / "analytics.db")
        self.store.initialize()
        self.day = datetime.now(IST).date()
        self.day_text = self.day.isoformat()
        self.lower, self.upper = day_bounds(self.day_text)
        self.now = datetime.fromtimestamp((self.lower + 100000) / 1000, timezone.utc)

    def seed(self, key="a"):
        viewer = "browser:" + digest(key)
        stamp = self.now.isoformat()
        with closing(self.store._connect()) as db, db:
            for i, action in enumerate(("dossier_open", "dossier_dwell", "like", "workspace_visit")):
                self.store._insert(db, viewer, "browser", digest(key,i), stamp,
                    self.now.date().isoformat(), action, "default",
                    {"article_id":"article-1","title":"Example","surface":"for_you","active_ms":6000,
                     "query":"secret","email":"private"}, occurred_at=stamp)
        base = self.lower + 1000
        self.store.record_engagement(key, [
            {"start_ms":base,"end_ms":base+15000,"surface":"for_you","state":"active","article_id":"article-1","title":"Example"},
            {"start_ms":base+5000,"end_ms":base+20000,"surface":"all_news","state":"active"},
        ], now=self.now)
        return viewer

    def test_overview_privacy_and_overlap(self):
        self.seed()
        self.seed("b")
        result = report(self.store,self.day_text,self.day_text,today=self.day)
        self.assertNotIn("viewers", result)
        self.assertNotIn("timeline", result)
        self.assertEqual(result["totals"]["viewers"],2)
        self.assertEqual(result["totals"]["active_ms"],40000)
        self.assertEqual(result["totals"]["events"],8)
        self.assertEqual(result["totals"]["qualified_reads"],2)
        self.assertEqual(result["workspace_ms"],{"for_you":10000,"all_news":30000})
        self.assertEqual(result["daily"][0]["active_ms"],40000)
        self.assertNotIn("secret",str(result))

    def test_individual_timeline_filter_and_page(self):
        viewer=self.seed()
        self.seed("b")
        result=report(self.store,self.day_text,self.day_text,viewer_id=viewer,
                      include_viewers=True,limit=1,offset=0,today=self.day)
        self.assertEqual(result["totals"]["viewers"],1)
        self.assertEqual(result["timeline"]["total"],4)
        self.assertEqual(len(result["timeline"]["items"]),1)
        self.assertEqual(result["article_times"][0]["active_ms"],5000)
        liked=report(self.store,self.day_text,self.day_text,viewer_id=viewer,
                     include_viewers=True,action="like",today=self.day)
        self.assertEqual(liked["timeline"]["total"],1)
        self.assertEqual(liked["timeline"]["items"][0]["action"],"like")
        self.assertNotIn("email",str(liked))
        with self.assertRaises(ValueError):
            report(self.store,self.day_text,self.day_text,viewer_id=viewer,today=self.day)

    def test_knox_scope_excludes_historical_browser_rows(self):
        employee = self.seed("knox-example")
        old = self.seed("pre-knox-browser")
        result = report(self.store, self.day_text, self.day_text, today=self.day,
                        include_viewers=True, current_viewer_ids={employee})
        self.assertEqual(result["identity_scope"], "knox")
        self.assertEqual(result["totals"]["viewers"], 1)
        self.assertEqual(result["totals"]["events"], 4)
        self.assertEqual(result["totals"]["active_ms"], 20000)
        self.assertEqual(result["legacy"]["events"], 4)
        self.assertEqual([row["viewer_id"] for row in result["viewers"]], [employee])
        with self.assertRaises(ValueError):
            report(self.store, self.day_text, self.day_text, today=self.day,
                   viewer_id=old, include_viewers=True, current_viewer_ids={employee})

    def test_ranges_and_empty(self):
        with self.assertRaises(ValueError):
            date_range((self.day-timedelta(days=30)).isoformat(),self.day_text,today=self.day)
        with self.assertRaises(ValueError):
            date_range(self.day_text,(self.day+timedelta(days=1)).isoformat(),today=self.day)
        data=report(self.store,self.day_text,self.day_text,today=self.day)
        self.assertEqual(data["totals"]["active_ms"],0)
        self.assertEqual(data["daily"][0]["viewers"],0)


if __name__ == "__main__":
    unittest.main()
