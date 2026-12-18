import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "news_scrapper/crawler"))

from scrapy import Request, Spider
from scrapy.crawler import Crawler
from scrapy.downloadermiddlewares.robotstxt import RobotsTxtMiddleware
from scrapy.exceptions import IgnoreRequest
from scrapy.http import Response
from scrapy.settings import Settings
from scrapy.statscollectors import MemoryStatsCollector
from twisted.internet.error import TimeoutError

from news_aggregator.middlewares import SourceAvailabilityMiddleware


def make_crawler():
    crawler = Crawler(Spider, Settings({"ROBOTSTXT_OBEY": True, "USER_AGENT": "TestBot"}))
    crawler.stats = MemoryStatsCollector(crawler)
    crawler.spider = Spider("availability_test")
    crawler.spider.crawler = crawler
    return crawler


class SourceAvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.crawler = make_crawler()
        self.guard = SourceAvailabilityMiddleware(self.crawler)

    def robots(self):
        return Request("https://slow.example/robots.txt", meta={"dont_obey_robotstxt": True})

    def test_robots_get_one_eight_second_attempt(self):
        request = self.robots()
        self.guard.process_request(request)
        self.assertEqual(request.meta["download_timeout"], 8)
        self.assertTrue(request.meta["dont_retry"])

    def test_robots_timeout_denies_crawling_and_isolates_host(self):
        request = self.robots()
        response = self.guard.process_exception(request, TimeoutError())
        self.assertIn(b"Disallow: /", response.body)
        with self.assertRaises(IgnoreRequest):
            self.guard.process_request(Request("https://slow.example/feed/"))
        self.assertIsNone(self.guard.process_request(Request("https://healthy.example/feed/")))

    def test_blocked_internal_robots_request_remains_deny_all(self):
        self.guard.block(self.robots(), "test")
        response = self.guard.process_request(self.robots())
        self.assertIn(b"Disallow: /", response.body)

    def test_robots_server_error_is_not_permission_to_crawl(self):
        request = self.robots()
        response = self.guard.process_response(request, Response(request.url, status=503))
        self.assertIn(b"Disallow: /", response.body)

    def test_missing_robots_response_keeps_framework_behavior(self):
        for status in (404, 410):
            request = self.robots()
            response = Response(request.url, status=status)
            self.assertIs(self.guard.process_response(request, response), response)
        self.assertFalse(self.guard.blocked_hosts)

    def test_normal_robots_rules_unchanged(self):
        request = self.robots()
        response = Response(request.url, body=b"User-agent: *\nDisallow: /private\n")
        self.assertIs(self.guard.process_response(request, response), response)

    def test_discovery_retries_are_bounded_but_article_defaults_stay(self):
        def parse_feed(response):
            pass
        discovery = Request("https://example.com/feed/", callback=parse_feed)
        self.guard.process_request(discovery)
        self.assertEqual(discovery.meta["max_retry_times"], 1)
        article = Request("https://example.com/article")
        self.guard.process_request(article)
        self.assertNotIn("max_retry_times", article.meta)
        self.assertNotIn("download_timeout", article.meta)

    def test_optional_feed_probe_does_not_retry(self):
        request = Request("https://example.com/rss.xml", meta={"common_feed_probe": True})
        self.guard.process_request(request)
        self.assertTrue(request.meta["dont_retry"])
        self.assertEqual(request.meta["download_timeout"], 8)

    def test_final_page_network_failure_blocks_host_once(self):
        request = Request("https://slow.example/feed/")
        for _ in range(2):
            self.assertIsNone(self.guard.process_exception(request, TimeoutError()))
        self.assertEqual(self.crawler.stats.get_value("source_availability/hosts_skipped"), 1)

    def test_programming_errors_are_not_classified_as_network_failures(self):
        self.assertIsNone(self.guard.process_exception(self.robots(), ValueError("bug")))
        self.assertFalse(self.guard.blocked_hosts)

    def test_next_crawl_retries_previously_failed_host(self):
        self.guard.block(self.robots(), "test")
        fresh = SourceAvailabilityMiddleware(make_crawler())
        self.assertIsNone(fresh.process_request(Request("https://slow.example/feed/")))

    def test_real_scrapy_robots_middleware_denies_after_timeout(self):
        robots = RobotsTxtMiddleware(self.crawler)
        async def download(request):
            self.guard.process_request(request)
            return self.guard.process_exception(request, TimeoutError())
        self.crawler.engine = SimpleNamespace(download_async=download)
        with self.assertRaises(IgnoreRequest):
            asyncio.run(robots.process_request(Request("https://slow.example/feed/")))
        self.assertEqual(self.crawler.stats.get_value("robotstxt/forbidden"), 1)
        self.assertIsNone(self.crawler.stats.get_value("robotstxt/exception_count"))


if __name__ == "__main__":
    unittest.main()
