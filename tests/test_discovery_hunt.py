import concurrent.futures
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request, Response

from news_scrapper.discovery_hunt import router as api
from news_scrapper.discovery_hunt.service import HuntStore, Window, WEEK_MS, configured_window

USER = "test.explorer"
OTHER = "another.explorer"
START = 100000
WINDOW = Window(START, START + WEEK_MS)


def request(peer="192.0.2.5", employee=USER, **headers):
    pairs = [] if employee is None else [(b"x-techaxis-knox-id", employee.encode())]
    pairs.extend((key.replace("_", "-").encode(), value.encode()) for key, value in headers.items())
    return Request({"type": "http", "method": "POST", "path": "/viewer/discovery-hunt/action",
                    "headers": pairs, "client": (peer, 12345), "server": ("localhost", 8000)})


class HuntTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.store = HuntStore(self.path / "discovery_hunt.db")

    def play(self, user=USER):
        self.store.offer(user, WINDOW, now=START)
        return self.store.transition(user, WINDOW, "start", now=START + 1)

    def event(self, event, key="", user=USER, now=START + 2):
        return self.store.record(user, WINDOW, event, article_key=key, now=now)

    def finish(self, user=USER, finish_time=START+10000):
        self.play(user)
        self.event("preferences_saved", user=user)
        self.event("personalized_feed", user=user)
        self.event("research_visited", user=user)
        for i in range(5):
            self.event("story_followed", str(i), user)
        self.event("knox_launch", user=user)
        return self.event("sri_d_visited", user=user, now=finish_time)

    def test_single_offer_across_threads(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(lambda _: self.store.offer(USER.upper(), WINDOW, now=START), range(16)))
        self.assertEqual(sum(r["show_intro"] for r in responses), 1)
        self.assertTrue(self.store.offer(OTHER, WINDOW, now=START)["show_intro"])

    def test_skip_and_quit_are_terminal(self):
        self.store.offer(USER, WINDOW, now=START)
        self.assertEqual(self.store.transition(USER, WINDOW, "skip", now=START+2)["status"], "skipped")
        self.assertFalse(self.store.offer(USER, WINDOW, now=START+3)["show_intro"])
        self.assertEqual(self.store.transition(USER, WINDOW, "start", now=START+4)["status"], "skipped")
        self.play(OTHER)
        self.assertEqual(self.store.transition(OTHER, WINDOW, "quit", now=START+3)["ended_at"], START+3)
        self.assertEqual(self.event("preferences_saved", user=OTHER)["status"], "quit")
        self.assertEqual(self.store.transition(OTHER, WINDOW, "start", now=START+5)["status"], "quit")

    def test_start_timestamp_never_resets(self):
        self.assertEqual(self.play()["started_at"], START+1)
        self.assertEqual(self.store.transition(USER, WINDOW, "start", now=START+80)["started_at"], START+1)

    def test_progress_requires_order_and_distinct_follows(self):
        self.assertEqual(self.event("research_visited")["status"], "unseen")
        self.play()
        self.assertEqual(self.event("personalized_feed")["step"], 0)
        self.assertEqual(self.event("research_visited")["step"], 0)
        self.event("preferences_saved")
        self.assertEqual(self.event("personalized_feed")["step"], 1)
        self.assertEqual(self.event("research_visited")["step"], 2)
        for _ in range(6):
            snapshot = self.event("story_followed", "same")
        self.assertEqual(snapshot["followed_count"], 1)
        for i in range(4):
            snapshot = self.event("story_followed", str(i))
        self.assertEqual(snapshot["step"], 3)
        self.assertEqual(snapshot["followed_count"], 5)
        self.assertEqual(self.event("sri_d_visited")["step"], 3)
        self.assertEqual(self.event("knox_launch")["step"], 4)
        done = self.event("sri_d_visited", now=START+400)
        self.assertEqual((done["step"], done["status"], done["ended_at"]), (5, "completed", START+400))
        self.assertEqual(self.event("sri_d_visited", now=START+500)["ended_at"], START+400)
        self.assertFalse(self.store.offer(USER, WINDOW, now=START+600)["show_intro"])
        self.assertEqual(self.store.transition(USER, WINDOW, "start", now=START+600)["status"], "completed")

    def test_expiry_blocks_offer_start_and_finish(self):
        self.assertFalse(self.store.offer(USER, WINDOW, now=START-1)["show_intro"])
        self.play()
        self.assertFalse(self.store.offer(OTHER, WINDOW, now=WINDOW.end)["available"])
        self.assertEqual(self.event("preferences_saved", now=WINDOW.end)["step"], 0)
        self.assertFalse(self.store.state(USER, WINDOW, now=WINDOW.end)["available"])

    def test_leaderboard_completed_only_ranked_by_duration(self):
        self.finish(USER, START+500)
        self.finish(OTHER, START+100)
        rows = self.store.leaderboard(USER, WINDOW, now=START+900)
        self.assertEqual([r["knox_id"] for r in rows], [OTHER, USER])
        self.assertEqual(self.store.leaderboard("not.played", WINDOW, now=START+900), [])
        self.assertEqual(self.store.leaderboard(USER, WINDOW, now=WINDOW.end), [])

    def test_dev_replay_separate_and_only_local_row(self):
        self.finish()
        preview = Window(0,0,True)
        with self.assertRaises(PermissionError):
            self.store.replay(USER, preview)
        dev = HuntStore(self.path / "discovery_hunt_dev.db")
        dev.offer(OTHER, preview, now=START)
        dev.offer(USER, preview, now=START)
        dev.transition(USER, preview, "skip", now=START+1)
        result = dev.replay(USER, preview, now=START+3)
        self.assertTrue(result["show_intro"])
        self.assertEqual(result["status"], "offered")
        self.assertEqual(dev.state(OTHER, preview, now=START+5)["status"], "offered")
        self.assertEqual(self.store.state(USER, WINDOW, now=START+5)["status"], "completed")


class BoundaryTests(unittest.TestCase):
    def test_window_requires_explicit_timezone_and_exact_week(self):
        with patch.dict(os.environ, {"TECHAXIS_IDENTITY_MODE":"sampark_sso",
            "DISCOVERY_HUNT_ENABLED":"true","DISCOVERY_HUNT_START_AT":"2026-12-18T00:00:00+05:30",
            "DISCOVERY_HUNT_DEV_REPLAY":"true", "NEWSSCRAPPER_ENV":"production"}, clear=False):
            result = configured_window()
            self.assertEqual(result.end-result.start, WEEK_MS)
            self.assertFalse(result.preview)
            with patch.dict(os.environ, {"DISCOVERY_HUNT_START_AT":"2026-12-18"}):
                self.assertIsNone(configured_window())
            with patch.dict(os.environ, {"DISCOVERY_HUNT_ENABLED":"false"}):
                self.assertIsNone(configured_window())

    def test_dev_replay_cannot_be_enabled_in_production_or_legacy(self):
        env = {"TECHAXIS_IDENTITY_MODE":"knox_development", "NEWSSCRAPPER_ENV":"production",
               "DISCOVERY_HUNT_ENABLED":"true", "DISCOVERY_HUNT_DEV_REPLAY":"true"}
        with patch.dict(os.environ, env):
            self.assertIsNone(configured_window())
            with patch.dict(os.environ, {"NEWSSCRAPPER_ENV":"development"}):
                self.assertTrue(configured_window().preview)
                with patch.dict(os.environ, {"TECHAXIS_IDENTITY_MODE":"legacy"}):
                    self.assertIsNone(configured_window())

    def test_router_rejects_forged_identity_and_server_only_actions(self):
        env = {"TECHAXIS_IDENTITY_MODE":"sampark_sso","TECHAXIS_SSO_AUTH_METHOD":"trusted_gateway",
               "TECHAXIS_SSO_TRUSTED_GATEWAY_IPS":"192.0.2.5"}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, env), \
             patch.object(api, "configured_window", return_value=WINDOW), \
             patch.object(api, "now_ms", return_value=START+1), \
             patch.object(api, "store_for", return_value=HuntStore(Path(temp)/"discovery_hunt.db")):
            for req in [request(peer="192.0.2.6"), request(employee=None)]:
                with self.assertRaises(HTTPException) as ctx:
                    api.offer(req, Response())
                self.assertEqual(ctx.exception.status_code, 401)
            with self.assertRaises(HTTPException) as ctx:
                api.offer(request(sec_fetch_site="cross-site"), Response())
            self.assertEqual(ctx.exception.status_code, 403)
            for event in ["preferences_saved", "personalized_feed", "story_followed"]:
                with self.assertRaises(HTTPException) as ctx:
                    api.action(request(), Response(), {"action":event, "knox_id":OTHER})
                self.assertEqual(ctx.exception.status_code, 422)
            with self.assertRaises(HTTPException) as ctx:
                api.replay(request(), Response())
            self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
