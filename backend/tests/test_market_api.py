from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

from fastapi import FastAPI

from app.adapters.market_data_adapter import parse_quote
from app.market_models import DailyBar, MinuteBar, QuoteSnapshot, SHANGHAI
from app.routers import market
from app.security_master import StockMaster, StockUniverseSnapshot
from app.services.market_store import MarketStore


class MarketApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.store = MarketStore(Path(self.directory.name) / "market.db")
        self.store.initialize()

    def tearDown(self):
        self.directory.cleanup()

    def test_watchlist_and_detail_use_completed_close_off_hours(self):
        dates = [date(2026, 12, day) for day in (10, 11, 14, 15)]
        now = datetime(2026, 12, 14, 16, tzinfo=SHANGHAI)
        for day, close in zip(dates, ("90", "100", "110", "120"), strict=True):
            self.store.write([DailyBar(
                symbol="600519", exchange="SSE", timestamp=datetime.combine(day, market.DAILY_OPEN, SHANGHAI),
                end_at=datetime.combine(day, market.DAILY_CLOSE, SHANGHAI),
                open=Decimal(close), high=Decimal(close), low=Decimal(close), close=Decimal(close),
                volume=100, amount=Decimal("10000"), source="sina_daily", as_of=None,
                fetched_at=datetime.combine(day, market.DAILY_CLOSE, SHANGHAI),
                is_complete=True, raw_fields={"date": str(day)}, raw_volume_unit="share", raw_amount_unit="CNY",
            )])
        service = market.MarketService(self.store)
        with patch.object(market, "datetime", wraps=datetime) as clock, \
             patch.object(market, "market_session", return_value="off_hours"), \
             patch.object(market, "trading_dates", return_value=frozenset(dates)), \
             patch.object(market._requests, "quote", side_effect=AssertionError("unexpected refresh")):
            clock.now.return_value = now
            detail = market.get_market_quote("600519", service)
            batch = market.get_watchlist_quotes(["600519", "SH600519", "000001"], service)
            self.assertEqual(batch[0], detail)
            result = detail.model_dump(mode="json")
            self.assertEqual((result["source"], result["trade_date"], result["price_status"]),
                             ("sina_daily", "2026-12-14", "recent_close"))
            self.assertEqual((result["latest_price"], result["prev_close"], result["change"], result["return_pct"]),
                             (110, 100, 10, 10))
            self.assertFalse(result["is_current"])
            self.assertEqual(batch[1].price_status, "unavailable")

            # An absent preceding session must not turn a multi-day move into a daily change.
            clock.now.return_value = now + timedelta(days=2)
            with patch.object(market, "trading_dates", return_value=frozenset([*dates, date(2026, 12, 16)])):
                initial = market.get_market_quote("600519", service).model_dump(mode="json")
                self.assertEqual(initial["price_status"], "historical")
                with self.store._connect() as connection:
                    connection.execute("DELETE FROM stock_daily_bars WHERE timestamp LIKE '2026-12-14%'")
                missing = market.get_market_quote("600519", service).model_dump(mode="json")
                self.assertEqual((missing["trade_date"], missing["prev_close"], missing["return_pct"]),
                                 ("2026-12-15", None, None))

    def test_status_empty_and_daily_api(self):
        empty = market.get_market_status("600519", self.store)
        self.assertEqual(empty.status, "empty")
        bar = DailyBar(
            symbol="600519", exchange="SSE", timestamp=datetime(2026, 12, 11, 1, 30, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 11, 7, tzinfo=timezone.utc), open=Decimal("1"), high=Decimal("2"),
            low=Decimal("1"), close=Decimal("2"), volume=100, amount=Decimal("200"), source="sina_daily",
            as_of=None, fetched_at=datetime(2026, 12, 12, tzinfo=timezone.utc), is_complete=True,
            raw_fields={"date": "2026-12-11"}, raw_volume_unit="share", raw_amount_unit="CNY",
        )
        self.store.write([bar])
        def cached_bars(store, _provider, symbol, exchange, interval, start, end, _now):
            if interval == "1d":
                return store.daily(symbol, exchange, "sina_daily", start, end), "available"
            return store.minutes(symbol, exchange, "sina_minute", 5, start, end), "available"

        with patch.object(market._requests, "bars", side_effect=cached_bars):
            response = market.get_market_bars(
                "SH600519", "1d", datetime(2026, 12, 11, tzinfo=timezone.utc),
                datetime(2026, 12, 12, tzinfo=timezone.utc), market.MarketService(self.store),
            )
        self.assertEqual(response.items[0].symbol, "600519")
        self.assertEqual(response.items[0].source, "sina_daily")

        minute = MinuteBar(
            symbol="600519", exchange="SSE", timestamp=datetime(2026, 12, 11, 1, 30, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 11, 1, 35, tzinfo=timezone.utc), interval_minutes=5,
            open=Decimal("1"), high=Decimal("2"), low=Decimal("1"), close=Decimal("2"), volume=100,
            amount=Decimal("200"), source="sina_minute", as_of=None,
            fetched_at=datetime(2026, 12, 12, tzinfo=timezone.utc), is_complete=True,
            raw_fields={"day": "2026-12-11 09:35:00"}, raw_volume_unit="share", raw_amount_unit="CNY",
        )
        self.store.write([minute])
        with patch.object(market._requests, "bars", side_effect=cached_bars):
            minute_response = market.get_market_bars(
                "600519", "5m", datetime(2026, 12, 11, tzinfo=timezone.utc),
                datetime(2026, 12, 12, tzinfo=timezone.utc), market.MarketService(self.store),
            )
        self.assertEqual(minute_response.interval, "5m")
        self.assertEqual(len(minute_response.items), 1)

    def test_quote_api_uses_primary_and_reports_status(self):
        now = datetime.now(timezone.utc)
        quote = QuoteSnapshot(
            symbol="600519", exchange="SSE", timestamp=now,
            open=Decimal("1"), high=Decimal("2"), low=Decimal("1"), close=Decimal("2"), prev_close=Decimal("1"),
            volume=100, amount=Decimal("200"), source="sina_quote", as_of=now,
            fetched_at=now, is_complete=True,
            raw_fields={"body": "fixture"}, raw_volume_unit="share", raw_amount_unit="CNY",
        )
        primary, backup = Mock(), Mock()
        primary.quote.return_value = quote
        backup.quote.side_effect = AssertionError("backup should not be called")
        with patch.object(market, "_primary", primary), patch.object(market, "_backup", backup):
            response = market.get_market_quote("600519", market.MarketService(self.store))
        self.assertIn(response.status, ("current", "recent"))
        backup.quote.assert_not_called()

    def test_environment_cold_cache_loads_indexes_and_isolates_provider_failure(self):
        now = datetime.now(timezone.utc)
        definitions = [
            ("SH000001", "SSE", "000001"),
            ("SZ399001", "SZSE", "399001"),
            ("SH000300", "SSE", "000300"),
            ("SZ399006", "SZSE", "399006"),
        ]
        stored = {}

        def bars_for(symbol, exchange):
            return [
                SimpleNamespace(symbol=symbol, exchange=exchange,
                                timestamp=now - timedelta(days=2), is_complete=True, adjustment="none",
                                end_at=now - timedelta(days=2) + timedelta(hours=5, minutes=30),
                                close=Decimal("100"), source="sina_index_daily"),
                SimpleNamespace(symbol=symbol, exchange=exchange,
                                timestamp=now - timedelta(days=1), is_complete=True, adjustment="none",
                                end_at=now - timedelta(days=1) + timedelta(hours=5, minutes=30),
                                close=Decimal("101"), source="sina_index_daily"),
            ]

        def daily(symbol, exchange, source, start, end):
            return stored.get(symbol, [])

        def write(rows, *, coverage=()):
            rows = list(rows)
            if rows:
                stored[rows[0].symbol] = rows
            return len(rows)

        provider = Mock()
        provider.daily.side_effect = [RuntimeError("one index unavailable"), *[
            bars_for(code, exchange) for _, exchange, code in definitions[1:]
        ]]
        retry_after = {}
        with patch.object(market, "_completed_sessions", return_value=tuple((now - timedelta(days=d)).astimezone(SHANGHAI).date() for d in (2, 1))), \
             patch.object(market, "_index_retry_after", retry_after), \
             patch.object(market, "_index_history", provider), \
             patch.object(self.store, "daily", side_effect=daily), \
             patch.object(self.store, "write", side_effect=write):
            response = market.get_market_environment(self.store)

        self.assertEqual([item.status for item in response.indexes],
                         ["unavailable", "available", "available", "available"])
        self.assertEqual(provider.daily.call_count, 4)
        self.assertIn("SH000001", retry_after)
        self.assertEqual(response.status, "partial")

    def test_environment_uses_cached_index_bars_without_upstream_call(self):
        now = datetime.now(timezone.utc)
        dates = tuple((now - timedelta(days=d)).astimezone(SHANGHAI).date() for d in (2, 1))
        def daily(code, exchange, source, start, end):
            return [SimpleNamespace(
                symbol=code, exchange=exchange, source=source, adjustment="none",
                timestamp=now - timedelta(days=d), end_at=now - timedelta(days=d, hours=-6),
                is_complete=True, close=Decimal("100"),
            ) for d in (2, 1)]

        provider = Mock()
        with patch.object(market, "_completed_sessions", return_value=dates), patch.object(
            market, "_index_history", provider,
        ), patch.object(self.store, "daily", side_effect=daily):
            response = market.get_market_environment(self.store)

        provider.daily.assert_not_called()
        self.assertEqual(len(response.indexes), 4)
        self.assertTrue(all(item.status == "available" for item in response.indexes))

    def test_environment_failure_uses_finite_cooldown_then_retries(self):
        now = datetime.now(timezone.utc)
        provider = Mock()
        provider.daily.side_effect = RuntimeError("temporary provider failure")
        retry_after = {}
        with patch.object(market, "_completed_sessions", return_value=tuple((now - timedelta(days=d)).astimezone(SHANGHAI).date() for d in (2, 1))), \
             patch.object(market, "_index_retry_after", retry_after), \
             patch.object(market, "_index_history", provider), \
             patch.object(self.store, "daily", return_value=[]):
            market.get_market_environment(self.store)
            first_count = provider.daily.call_count
            market.get_market_environment(self.store)
            self.assertEqual(provider.daily.call_count, first_count)
            self.assertTrue(retry_after)
            self.assertTrue(all(value > datetime.now(timezone.utc) for value in retry_after.values()))

            expired = {symbol: datetime.min.replace(tzinfo=timezone.utc) for symbol in retry_after}
            with patch.object(market, "_index_retry_after", expired):
                market.get_market_environment(self.store)
            self.assertEqual(provider.daily.call_count, first_count * 2)

    def test_security_list_uses_recorded_partial_coverage(self):
        now = datetime.now(timezone.utc)
        item = StockMaster(
            symbol="600519", exchange="SSE", name="贵州茅台", list_date=date(2001, 8, 27),
            source="test", fetched_at=now, valid_from=date(2026, 12, 13),
        )
        snapshot = StockUniverseSnapshot(
            trade_date=date(2026, 12, 13), universe_type="CN_A_SHARE", total_count=5583,
            valid_count=1, excluded_count=0, source="test", fetched_at=now, coverage_status="partial",
        )
        self.store.write_security_master([item], snapshot)
        with patch.object(market, "_store", self.store), patch.object(market, "_security_loaded", False):
            response = market.list_securities()

        self.assertEqual(response.total_count, 5583)
        self.assertEqual(response.valid_count, 1)
        self.assertEqual(response.coverage_status, "partial")
        self.assertEqual(response.source, "test")

    def test_security_list_retries_unavailable_snapshot_after_cooldown(self):
        now = datetime.now(timezone.utc)
        empty_snapshot = StockUniverseSnapshot(
            trade_date=now.date(), universe_type="CN_A_SHARE", total_count=0,
            valid_count=0, excluded_count=0, source="test", fetched_at=now,
            coverage_status="unavailable",
        )
        self.store.write_security_master([], empty_snapshot)
        item = StockMaster(
            symbol="600519", exchange="SSE", name="贵州茅台", list_date=date(2001, 8, 27),
            source="test", fetched_at=now, valid_from=now.date(), status="partial",
        )
        partial_snapshot = empty_snapshot.model_copy(update={
            "total_count": 1, "valid_count": 0, "fetched_at": now,
            "coverage_status": "partial",
        })
        provider = Mock()
        provider.fetch_current.return_value = ([item], partial_snapshot)
        expired_cooldown = now - timedelta(seconds=1)
        with patch.object(market, "_store", self.store), \
             patch.object(market, "_security_loaded", False), \
             patch.object(market, "_security_retry_after", expired_cooldown), \
             patch.object(market, "_security_master", provider):
            response = market.list_securities()

        provider.fetch_current.assert_called_once_with()
        self.assertEqual(response.coverage_status, "partial")
        self.assertEqual(response.valid_count, 0)


if __name__ == "__main__":
    unittest.main()
