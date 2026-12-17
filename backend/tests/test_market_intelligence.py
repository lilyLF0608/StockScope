from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest

from app.market_intelligence import breadth_counts, return_pct, volume_ratio
from app.services.market_intelligence import MarketIntelligenceService


class MarketIntelligenceTests(unittest.TestCase):
    def test_returns_and_breadth(self):
        self.assertEqual(return_pct(Decimal("110"), Decimal("100")), Decimal("10"))
        counts = breadth_counts([Decimal("1"), Decimal("-1"), Decimal("0"), None])
        self.assertEqual((counts["up_count"], counts["down_count"], counts["flat_count"]), (1, 1, 1))
        self.assertEqual(counts["advance_decline"], 0)

    def test_volume_ratio_requires_twenty_valid_bars(self):
        self.assertIsNone(volume_ratio(200, [100] * 19))
        self.assertEqual(volume_ratio(200, [100] * 20), Decimal(2))

    def test_volume_event_and_partial_breadth(self):
        now = datetime(2026, 12, 11, tzinfo=timezone.utc)
        bar = SimpleNamespace(symbol="600519", exchange="SSE", timestamp=now, as_of=None,
                              fetched_at=now, end_at=now, is_complete=True, volume=300, close=Decimal("110"), source="test")
        event = MarketIntelligenceService().volume_event(bar, [100] * 20, Decimal("100"), interval="1d")
        self.assertEqual(event.event_type, "volume_up")
        snapshot = MarketIntelligenceService().breadth([Decimal("1"), None], universe="sample", timestamp=now, source="test")
        self.assertEqual(snapshot.status, "partial")
        self.assertEqual(snapshot.coverage_ratio, Decimal("0.5"))


if __name__ == "__main__":
    unittest.main()
