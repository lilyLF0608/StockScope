"""Live HTTP contract checks; run while uvicorn is listening on port 8000."""

import json
import unittest
from urllib.error import HTTPError
from urllib.parse import quote as urlquote
from urllib.request import Request, urlopen


BASE = "http://127.0.0.1:8000/api/v1"


def get_json(path: str):
    with urlopen(BASE + path, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


class LiveAPIContractTests(unittest.TestCase):
    def test_health_and_search(self):
        status, health = get_json("/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["data_source"], "mock")
        self.assertTrue(health["timestamp"])
        self.assertIn("600519", [item["symbol"] for item in get_json("/stocks/search?q=600519")[1]["items"]])
        self.assertEqual(get_json("/stocks/search?q=" + urlquote("贵州茅台"))[1]["items"][0]["symbol"], "600519")

    def test_preset_and_unknown_quotes(self):
        for symbol, expected_name in (("600519", "贵州茅台"), ("000001", "平安银行"), ("SH000001", "上证指数")):
            quote = get_json(f"/stocks/{symbol}/quote")[1]
            self.assertEqual(quote["name"], expected_name)
            self.assertEqual(quote["symbol"], symbol)
            self.assertTrue(quote["is_mock"])
            self.assertEqual(quote["data_source"], "mock")
        self.assertNotEqual(get_json("/stocks/000001/quote")[1]["name"], get_json("/stocks/SH000001/quote")[1]["name"])
        unknown_first = get_json("/stocks/600000/quote")[1]
        unknown_second = get_json("/stocks/600000/quote")[1]
        self.assertEqual(unknown_first, unknown_second)
        self.assertEqual(unknown_first["exchange"], "SSE")

    def test_ranges_quote_alignment_and_ohlcv(self):
        quote = get_json("/stocks/600519/quote")[1]
        expected = {"1D": 48, "5D": 5, "1M": 20, "1Y": 240}
        for range_name, count in expected.items():
            response = get_json(f"/stocks/600519/history?range={range_name}")[1]
            points = response["points"]
            self.assertEqual(response["symbol"], quote["symbol"])
            self.assertEqual(len(points), count)
            self.assertEqual(points[-1]["close"], quote["price"])
            for point in points:
                self.assertGreaterEqual(point["high"], max(point["open"], point["close"]))
                self.assertLessEqual(point["low"], min(point["open"], point["close"]))
                self.assertGreaterEqual(point["high"], point["low"])
                self.assertGreaterEqual(point["volume"], 0)
        daily_volume = sum(point["volume"] for point in get_json("/stocks/600519/history?range=1D")[1]["points"])
        self.assertEqual(daily_volume, quote["volume"])
        self.assertAlmostEqual(quote["change"], round(quote["price"] - quote["prev_close"], 2), places=2)

    def test_invalid_inputs_have_standard_errors_and_cors(self):
        try:
            get_json("/stocks/INVALID/quote")
            self.fail("Invalid symbol should fail")
        except HTTPError as error:
            self.assertEqual(error.code, 422)
            body = json.loads(error.read().decode("utf-8"))
            self.assertEqual(body["error"]["code"], "invalid_symbol")
        try:
            get_json("/stocks/SH000002/quote")
            self.fail("Unsupported index symbol should return 404")
        except HTTPError as error:
            self.assertEqual(error.code, 404)
            self.assertEqual(json.loads(error.read().decode("utf-8"))["error"]["code"], "unknown_symbol")
        try:
            get_json("/stocks/600519/history?range=2D")
            self.fail("Invalid range should fail")
        except HTTPError as error:
            self.assertEqual(error.code, 422)
            self.assertIn("error", json.loads(error.read().decode("utf-8")))
        request = Request(BASE + "/health", headers={"Origin": "http://127.0.0.1:5173"})
        with urlopen(request, timeout=10) as response:
            self.assertEqual(response.headers.get("access-control-allow-origin"), "http://127.0.0.1:5173")


if __name__ == "__main__":
    unittest.main()
