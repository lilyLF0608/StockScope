"""FIXTURE storage and MOCK_PROVIDER quote selection regression cases."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from app.routers import market
from app.adapters.market_data_adapter import WebQuoteAdapter
from app.services import market_requests
from app.services.market_store import MarketStore
from test_market_data import quote_sample


class IntradayAcceptanceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = MarketStore(Path(directory.name) / "intraday.sqlite")
        self.store.initialize()
        self.now = datetime.now(timezone.utc)
        self.service = market.MarketService(self.store)

    def quote(self, sample, age=2, complete=True):
        as_of = self.now - timedelta(seconds=age)
        return quote_sample(sample).model_copy(update={
            "timestamp": as_of, "as_of": as_of, "fetched_at": self.now,
            "is_complete": complete,
        })

    def test_fixture_snapshot_history_source_identity_and_out_of_order_writes(self):
        original = quote_sample(0)
        backup = quote_sample(2)
        newer = original.model_copy(update={"fetched_at": original.fetched_at + timedelta(seconds=5)})
        later = newer.model_copy(update={
            "timestamp": newer.as_of + timedelta(seconds=1), "as_of": newer.as_of + timedelta(seconds=1),
        })
        self.assertEqual(self.store.write([backup, later, original]), 3)
        self.assertEqual(self.store.write([newer]), 1)
        self.assertEqual(self.store.write([original, newer, backup]), 0)
        self.assertEqual(self.store.latest_quote("600519", "SSE", source="sina_quote"), later)
        self.assertEqual(self.store.latest_quote("600519", "SSE", source="tencent_quote"), backup)
        with self.store._connect() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM stock_quote_snapshots").fetchone()[0], 3)
        self.assertNotEqual(later.as_of, later.fetched_at)
        self.assertIn("body", backup.raw_fields)
        self.assertEqual((original.raw_volume_unit, backup.raw_volume_unit), ("share", "lot"))

    def test_mock_provider_quote_matrix_through_route(self):
        valid_primary, valid_backup = self.quote(0), self.quote(2)
        timeout = TimeoutError("injected timeout")
        http_error = HTTPError("https://example.invalid", 503, "injected 503", {}, None)
        scenarios = (
            ("primary", valid_primary, valid_backup, "sina_quote", "current", False),
            ("timeout", timeout, valid_backup, "tencent_quote", "current", True),
            ("HTTP 503", http_error, valid_backup, "tencent_quote", "current", True),
            ("incomplete", self.quote(0, complete=False), valid_backup, "tencent_quote", "current", True),
            ("expired", self.quote(0, 120), valid_backup, "tencent_quote", "current", True),
            ("wrong trade date", self.quote(0, 86400), valid_backup, "tencent_quote", "current", True),
            ("both fail", timeout, http_error, None, "unavailable", True),
            ("both expired", self.quote(0, 120), self.quote(2, 121), "sina_quote", "stale", True),
        )
        for label, primary_result, backup_result, source, status, calls_backup in scenarios:
            with self.subTest(label=label), TemporaryDirectory() as directory:
                store = MarketStore(Path(directory) / "case.sqlite")
                store.initialize()
                primary, backup = Mock(), Mock()
                for provider, result in ((primary, primary_result), (backup, backup_result)):
                    if isinstance(result, Exception):
                        provider.quote.side_effect = result
                    else:
                        provider.quote.return_value = result
                with patch.multiple(market, _requests=market_requests.MarketRequests(), _primary=primary, _backup=backup), \
                     patch.object(market_requests, "market_session", return_value="trading"), \
                     patch.object(market_requests, "market_data_enabled", return_value=True):
                    response = market.get_market_quote("600519", market.MarketService(store))
                self.assertEqual((response.source, response.status), (source, status))
                self.assertEqual(response.is_current, status == "current")
                self.assertEqual(response.price_status, {
                    "current": "live", "stale": "historical", "unavailable": "unavailable",
                }[status])
                self.assertEqual(backup.quote.call_count, int(calls_backup))
                if response.is_current:
                    self.assertLessEqual(self.now - response.as_of, market_requests.MAX_QUOTE_AGE)
                    self.assertEqual(response.fetched_at, self.now)

    def test_mock_provider_cooldown_blocks_repeat_and_restores_primary(self):
        requests = market_requests.MarketRequests()
        provider = Mock(side_effect=[TimeoutError("injected"), self.quote(0)])
        with patch.object(market_requests, "market_data_enabled", return_value=True), \
             patch.object(market_requests, "monotonic", return_value=100) as clock:
            with self.assertRaises(market.MarketSourceError):
                requests.upstream("sina_quote", provider)
            clock.return_value = 159
            with self.assertRaisesRegex(market.MarketSourceError, "cooling down"):
                requests.upstream("sina_quote", provider)
            provider.assert_called_once()
            clock.return_value = 161
            self.assertEqual(requests.upstream("sina_quote", provider).source, "sina_quote")
            self.assertEqual(provider.call_count, 2)

    def test_targeted_forced_refresh_bypasses_cached_quote_and_exercises_sina_timeout(self):
        cached = self.quote(0)
        self.store.write([cached])
        requests = market_requests.MarketRequests()
        cache_key = (str(self.store.db_path), "600519", "SSE", "quote")
        unrelated_key = (str(self.store.db_path), "000001", "SZSE", "quote")
        requests.quote_attempts[cache_key] = 10**12
        requests.quote_attempts[unrelated_key] = 10**12

        class TimeoutTransport:
            def __init__(self):
                self.calls = []

            def __call__(self, request, timeout):
                self.calls.append((request.full_url, timeout))
                raise socket.timeout("one-shot Sina timeout")

        transport = TimeoutTransport()
        primary = WebQuoteAdapter("sina_quote", transport=transport)
        backup = Mock()
        backup.quote.return_value = self.quote(2)

        with patch.object(market_requests, "market_session", return_value="trading"), \
             patch.object(market_requests, "market_data_enabled", return_value=True):
            cached_result, _, _ = requests.quote(
                self.store, self.service, primary, backup, "600519", "SSE", self.now,
            )
            self.assertEqual(cached_result, cached)
            self.assertEqual(transport.calls, [])
            backup.assert_not_called()

            result, session, status = requests.quote(
                self.store, self.service, primary, backup, "600519", "SSE",
                self.now + timedelta(seconds=31), force_refresh=True,
            )

        self.assertEqual(len(transport.calls), 1)
        self.assertEqual(transport.calls[0][0], "https://hq.sinajs.cn/list=sh600519")
        self.assertEqual(result.source, "tencent_quote")
        self.assertEqual((session, status), ("trading", "current"))
        backup.quote.assert_called_once_with("600519", "SSE")
        self.assertEqual(requests.quote_attempts[unrelated_key], 10**12)
        self.assertEqual(self.store.latest_quote("600519", "SSE", source="tencent_quote"), result)
