import unittest

from app.adapters.tavily_search_adapter import TavilySearchAdapter, parse_search_results


class TavilyAdapterTests(unittest.TestCase):
    def test_results_become_stock_scoped_news_with_published_dates(self):
        payload = {"results": [{
            "title": "公司获得新订单",
            "url": "https://example.com/story",
            "content": "Search result excerpt",
            "published_date": "2026-12-04T01:20:00Z",
        }, {"title": "missing url", "content": "skip"}]}
        items = parse_search_results(payload, "600519")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source, "tavily_search")
        self.assertEqual(items[0].published_at, "2026-12-04 09:20")
        self.assertEqual(items[0].raw_content, "Search result excerpt")

    def test_missing_key_is_explicit_and_does_not_make_requests(self):
        adapter = TavilySearchAdapter(api_key="")
        self.assertFalse(adapter.configured)
        with self.assertRaisesRegex(RuntimeError, "未配置"):
            adapter.fetch("600519")


if __name__ == "__main__":
    unittest.main()
