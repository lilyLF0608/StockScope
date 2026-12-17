from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest

from app.services.market_indicators import calculate_indicators


def bars(count: int, *, incomplete_index: int | None = None):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [SimpleNamespace(
        timestamp=start + timedelta(days=index), close=Decimal(index + 1),
        is_complete=index != incomplete_index,
    ) for index in range(count)]


class IndicatorTests(unittest.TestCase):
    def test_ma_windows_and_alignment(self):
        result = calculate_indicators(bars(60))
        self.assertIsNone(result[3]["ma5"])
        self.assertEqual(result[4]["ma5"], Decimal("3"))
        self.assertEqual(result[59]["ma60"], Decimal("30.5"))
        self.assertEqual(len(result), 60)
        self.assertEqual(result[0]["timestamp"], bars(60)[0].timestamp.isoformat())

    def test_macd_uses_12_26_9_and_histogram_is_doubled(self):
        result = calculate_indicators(bars(40))
        self.assertIsNone(result[24]["dea"])
        self.assertIsNotNone(result[33]["dif"])
        self.assertIsNotNone(result[33]["dea"])
        self.assertEqual(result[33]["macd"], (result[33]["dif"] - result[33]["dea"]) * 2)

    def test_wilder_rsi_first_value_and_insufficient_windows(self):
        result = calculate_indicators(bars(25))
        self.assertIsNone(result[5]["rsi6"])
        self.assertIsNotNone(result[6]["rsi6"])
        self.assertIsNone(result[23]["rsi24"])
        self.assertEqual(result[24]["rsi6"], Decimal("100"))

    def test_incomplete_bar_has_nulls_and_does_not_change_completed_series(self):
        result = calculate_indicators(bars(10, incomplete_index=5))
        self.assertTrue(all(value is None for key, value in result[5].items() if key != "timestamp"))
        self.assertIsNotNone(result[9]["ma5"])


if __name__ == "__main__":
    unittest.main()
