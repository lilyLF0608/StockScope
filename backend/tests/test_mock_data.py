import unittest

from app.adapters.mock_data_adapter import InvalidSymbolError, MockDataAdapter, UnknownSymbolError, PRESETS
from app.schemas import HistoryResponse, QuoteResponse, StockSearchResponse
from app.services.stock_service import StockService


class MockDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = StockService(MockDataAdapter())

    def test_preset_name_search_and_index_are_distinct(self) -> None:
        self.assertEqual(self.service.search("贵州茅台")["items"][0]["symbol"], "600519")
        bank = self.service.quote("000001")
        index = self.service.quote("SH000001")
        self.assertEqual(bank["name"], "平安银行")
        self.assertEqual(index["name"], "上证指数")
        self.assertNotEqual(bank["symbol"], index["symbol"])

    def test_unknown_legal_code_is_deterministic(self) -> None:
        self.assertEqual(self.service.quote("600000"), self.service.quote("600000"))
        self.assertEqual(self.service.history("600000", "1Y"), self.service.history("600000", "1Y"))
        self.assertEqual(self.service.quote("600000")["exchange"], "SSE")

    def test_history_ranges_and_ohlcv_consistency(self) -> None:
        quote = self.service.quote("600519")
        expected_counts = {"1D": 48, "5D": 5, "1M": 20, "1Y": 240}
        for range_name, count in expected_counts.items():
            points = self.service.history("600519", range_name)["points"]
            self.assertEqual(len(points), count)
            for point in points:
                self.assertGreaterEqual(point["high"], max(point["open"], point["close"]))
                self.assertLessEqual(point["low"], min(point["open"], point["close"]))
                self.assertGreaterEqual(point["high"], point["low"])
                self.assertGreaterEqual(point["volume"], 0)
            self.assertEqual(points[-1]["close"], quote["price"])
        intraday = self.service.history("600519", "1D")["points"]
        self.assertEqual(sum(point["volume"] for point in intraday), quote["volume"])
        self.assertEqual(intraday[0]["open"], quote["open"])
        self.assertEqual(max(point["high"] for point in intraday), quote["high"])
        self.assertEqual(min(point["low"] for point in intraday), quote["low"])

    def test_invalid_symbol_and_range_are_rejected(self) -> None:
        with self.assertRaises(InvalidSymbolError):
            self.service.quote("INVALID")
        with self.assertRaises(ValueError):
            self.service.history("600519", "2D")
        with self.assertRaises(UnknownSymbolError):
            self.service.quote("SH000002")

    def test_response_models_validate_service_payloads(self) -> None:
        quote = self.service.quote("300750")
        self.assertTrue(QuoteResponse.model_validate(quote).is_mock)
        self.assertEqual(len(StockSearchResponse.model_validate(self.service.search("茅台")).items), 1)
        self.assertEqual(len(HistoryResponse.model_validate(self.service.history("300750", "5D")).points), 5)

    def test_all_instruments_have_consistent_daily_and_intraday_data(self) -> None:
        for symbol in [*PRESETS, "600000", "301123", "920001"]:
            with self.subTest(symbol=symbol):
                quote = self.service.quote(symbol)
                self.assertEqual(quote["change"], round(quote["price"] - quote["prev_close"], 2))
                self.assertEqual(quote["change_pct"], round(quote["change"] / quote["prev_close"] * 100, 2))
                self.assertEqual(quote["turnover"], round(quote["price"] * quote["volume"], 2))
                for period in ("1D", "5D", "1M", "1Y"):
                    points = self.service.history(symbol, period)["points"]
                    self.assertEqual(points[-1]["close"], quote["price"])
                    self.assertEqual([p["time"] for p in points], sorted(set(p["time"] for p in points)))
                    for point in points:
                        self.assertGreaterEqual(point["high"], max(point["open"], point["close"]))
                        self.assertLessEqual(point["low"], min(point["open"], point["close"]))
                        self.assertGreaterEqual(point["volume"], 0)
                intraday = self.service.history(symbol, "1D")["points"]
                self.assertEqual(sum(p["volume"] for p in intraday), quote["volume"])
                self.assertEqual(max(p["high"] for p in intraday), quote["high"])
                self.assertEqual(min(p["low"] for p in intraday), quote["low"])


if __name__ == "__main__":
    unittest.main()
