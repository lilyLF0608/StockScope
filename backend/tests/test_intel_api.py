import tempfile
import unittest
from pathlib import Path

from app.adapters.eastmoney_news_adapter import RawIntelItem
from app.routers.intel import fetch_intel, get_intel_fetch_run, list_intel
from app.schemas import IntelFetchRequest
from app.services.intel_store import IntelStore


class FakeAdapter:
    def __init__(self, source: str, title: str, content: str, url: str, date: str = "2026-12-04 09:30"):
        self.source, self.title, self.content, self.url = source, title, content, url
        self.date = date

    def fetch(self, query: str, limit: int = 15):
        return [RawIntelItem(query, self.source, self.title, self.content, self.url, self.date)], "snapshot"


class IntelAPITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = IntelStore(Path(self.temp_dir.name) / "api.db")
        self.news = FakeAdapter("eastmoney_news", "Stock news", "<p>Raw&nbsp;text</p>", "https://finance.eastmoney.com/a/news.html")
        self.announcements = FakeAdapter("cninfo_announcement", "Company announcement", "Company announcement metadata", "https://static.cninfo.com.cn/test.PDF")
        self.search = FakeAdapter("tavily_search", "公司中标重大项目公告", "Web search snippet", "https://example.com/news", "2026-12-04 09:31")
        self.search.configured = True

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_fetch_aggregates_sources_and_repeat_is_idempotent(self):
        first = fetch_intel(IntelFetchRequest(query="SH600519"), self.store, self.news, self.announcements, self.search)
        self.assertEqual((first.fetched, first.inserted, first.skipped), (3, 3, 0))
        self.assertEqual(first.status, "success")
        self.assertEqual({result.source for result in first.source_results}, {"eastmoney_news", "cninfo_announcement", "tavily_search"})
        self.assertEqual(get_intel_fetch_run(first.run_id, self.store).run_id, first.run_id)
        second = fetch_intel(IntelFetchRequest(query="600519"), self.store, self.news, self.announcements, self.search)
        self.assertEqual((second.inserted, second.skipped), (0, 3))
        all_items = list_intel(query="600519", source="all", sort="time", limit=50, store=self.store)
        announcements = list_intel(query="600519", source="announcement", limit=50, store=self.store)
        search = list_intel(query="600519", source="search", sort="hot", limit=50, store=self.store)
        self.assertEqual(all_items.total, 3)
        self.assertEqual(announcements.total, 1)
        self.assertEqual(search.total, 1)
        self.assertGreaterEqual(search.items[0].hot_score, 5)
        news = next(item for item in all_items.items if item.source == "eastmoney_news")
        self.assertEqual(news.raw_content, "<p>Raw&nbsp;text</p>")
        self.assertEqual(news.clean_content, "Raw text")

    def test_invalid_code_is_rejected(self):
        with self.assertRaises(ValueError):
            fetch_intel(IntelFetchRequest(query="INVALID"), self.store, self.news, self.announcements, self.search)


if __name__ == "__main__":
    unittest.main()
