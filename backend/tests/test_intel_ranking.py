import unittest
from datetime import datetime, timezone, timedelta

from app.services.intel_ranking import hot_score, rank_hot


class IntelRankingTests(unittest.TestCase):
    def test_recent_event_title_scores_above_old_generic_item(self):
        now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone(timedelta(hours=8)))
        fresh = {"title": "公司中标重大项目公告", "published_at": "2026-12-04 11:30", "source": "eastmoney_news"}
        old = {"title": "市场午间资讯", "published_at": "2026-12-01 11:30", "source": "eastmoney_news"}
        self.assertGreater(hot_score(fresh, now), hot_score(old, now))
        self.assertEqual(rank_hot([old, fresh], now=now)[0]["title"], fresh["title"])


if __name__ == "__main__":
    unittest.main()
