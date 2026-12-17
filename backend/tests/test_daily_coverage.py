"""Daily coverage replay with an archived FIXTURE and temporary SQLite."""

from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from app.adapters.market_data_adapter import parse_sina_daily
from app.market_models import QuoteSnapshot, SHANGHAI, utc_text
from app.routers import market
from app.services import market_requests
from app.services.market_indicators import calculate_indicators
from app.services.market_store import MarketStore


def at(day, hour=9, minute=30):
    return datetime.combine(day, time(hour, minute), SHANGHAI)


class DailyCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).parent / "fixtures" / "stage4_600519_daily.csv"
        fetched_at = at(date(2026, 12, 12))
        with path.open(encoding="utf-8", newline="") as file:
            cls.fixture = {
                date.fromisoformat(row["date"]): parse_sina_daily(row, "600519", "SSE", fetched_at)
                for row in csv.DictReader(file)
            }
        cls.days = list(cls.fixture)

    def setUp(self):
        self.clock = self.enterContext(patch.object(market_requests, "monotonic", return_value=100))
        self.enterContext(patch.object(market_requests, "sleep"))
        self.enterContext(patch.object(market_requests, "market_data_enabled", return_value=True))
        self.calendar = self.enterContext(patch.object(market_requests, "trading_dates"))
        self.enterContext(patch.object(market, "trading_dates", self.calendar))
        self.window = self.days[-7:]
        self.calendar.return_value = frozenset(self.window)
        self.now = at(self.days[-1] + timedelta(days=1))
        self.store = self.new_store()
        self.requests = market_requests.MarketRequests()
        self.provider = Mock()
        self.provider.daily.return_value = []

    def new_store(self):
        directory = self.enterContext(TemporaryDirectory())
        store = MarketStore(Path(directory) / "daily.sqlite")
        store.initialize()
        return store

    def load(self, days):
        self.store.write(self.fixture[day] for day in days)

    def read(self, start=None, end=None, now=None):
        return self.requests.bars(
            self.store, self.provider, "600519", "SSE", "1d", start or at(self.window[0]),
            end or self.now, now or self.now,
        )

    def test_complete_cache_ignores_weekend_and_requires_no_upstream(self):
        self.assertTrue(any((right-left).days == 3 for left, right in zip(self.window, self.window[1:])))
        self.load(self.window)
        self.assertEqual(self.read()[1], "available")
        self.assertEqual(self.read()[1], "available")
        self.provider.daily.assert_not_called()

    def test_half_open_time_boundaries(self):
        self.load(self.window)
        rows, coverage = self.read(at(self.window[0], 9, 31), at(self.window[-1]))
        self.assertEqual(coverage, "available")
        self.assertEqual([row.timestamp for row in rows if row.timestamp >= at(self.window[0], 9, 31)],
                         [self.fixture[day].timestamp for day in self.window[1:-1]])
        self.provider.daily.assert_not_called()

    def test_holiday_is_not_a_missing_bar(self):
        # October 1 is a national holiday. Use the archived names/dates on its two sides.
        left = max(day for day in self.days if day < date(2026, 10, 1))
        right = min(day for day in self.days if day > date(2026, 10, 1))
        self.calendar.return_value = frozenset((left, right))
        self.load([left, right])
        self.assertEqual(self.read(at(left), at(right, 16))[1], "available")
        self.provider.daily.assert_not_called()

    def test_first_last_and_middle_missing_even_with_legacy_coverage_then_repair(self):
        identity = ("600519", "SSE", "sina_daily", "1d")
        for index in (0, -1, 3):
            with self.subTest(index=index):
                self.store = self.new_store()
                self.requests = market_requests.MarketRequests()
                self.provider.daily.reset_mock()
                self.provider.daily.return_value = []
                missing = self.window[index]
                self.load(day for day in self.window if day != missing)
                self.store.write([], coverage=[(*identity, utc_text(at(self.window[0])), utc_text(self.now), None)])
                self.assertEqual(self.read()[1], "partial")
                self.provider.daily.assert_called_once_with("600519", "SSE", missing, missing)
                self.clock.return_value += 31
                self.provider.daily.return_value = [self.fixture[missing], self.fixture[missing]]
                rows, coverage = self.read()
                self.assertEqual(coverage, "available")
                self.assertEqual(len(rows), len(self.window))
                self.assertEqual(self.read()[1], "available")
                self.assertEqual(self.provider.daily.call_count, 2)

    def test_source_and_incomplete_current_bar_do_not_fill_gap(self):
        current = self.window[-1]
        intraday = at(current, 14)
        provisional = self.fixture[current].model_copy(update={"is_complete": False, "fetched_at": intraday})
        self.load(self.window[:-1])
        self.store.write([provisional, self.fixture[current].model_copy(update={"source": "other_source"})])
        self.assertEqual(self.read(end=intraday, now=intraday)[1], "partial")
        self.provider.daily.assert_not_called()
        rows, status = self.read()
        self.assertEqual(status, "partial")
        self.assertFalse(rows[-1].is_complete)
        self.provider.daily.assert_called_once_with("600519", "SSE", current, current)

    def test_unknown_calendar_never_claims_available(self):
        self.load(self.window)
        for calendar in (frozenset(), frozenset(self.window[1:-1])):
            with self.subTest(calendar=calendar):
                self.calendar.return_value = calendar
                self.assertEqual(self.read()[1], "partial")
        self.provider.daily.assert_not_called()

    def test_timeout_http_error_and_empty_preserve_existing_bars(self):
        self.load(self.window[:-1])
        for error in (TimeoutError(), HTTPError("https://example.invalid", 503, "fixture", {}, None), None):
            with self.subTest(error=error):
                self.requests = market_requests.MarketRequests()
                self.provider.daily.side_effect = error
                rows, coverage = self.read()
                self.assertEqual(coverage, "partial")
                self.assertEqual(len(rows), len(self.window)-1)

    def test_partial_response_and_disjoint_gaps(self):
        missing = (self.window[0], self.window[1], self.window[-1])
        self.load(day for day in self.window if day not in missing)
        self.provider.daily.side_effect = [[self.fixture[missing[1]]], [self.fixture[missing[-1]]]]
        rows, coverage = self.read()
        self.assertEqual(coverage, "partial")
        self.assertEqual(len(rows), len(self.window)-1)
        self.assertEqual([c.args[2:] for c in self.provider.daily.call_args_list],
                         [(missing[0], missing[1]), (missing[-1], missing[-1])])

    def test_concurrent_success_or_empty_does_not_repeat_same_gap(self):
        self.load(self.window[:-1])
        for reply, expected in (([], "partial"), ([self.fixture[self.window[-1]]], "available")):
            self.clock.return_value += 31
            self.provider.daily.reset_mock()
            self.provider.daily.return_value = reply
            barrier = Barrier(2)
            def request():
                barrier.wait(timeout=3)
                return self.read()[1]
            with ThreadPoolExecutor(max_workers=2) as workers:
                jobs = [workers.submit(request) for _ in range(2)]
                self.assertEqual([job.result(timeout=5) for job in jobs], [expected, expected])
            self.provider.daily.assert_called_once()

    def test_completed_bar_protected_from_provisional_and_older_writes(self):
        row = self.fixture[self.window[0]]
        self.store.write([row])
        self.assertEqual(self.store.write([
            row.model_copy(update={"fetched_at": row.fetched_at - timedelta(hours=1)}),
            row.model_copy(update={"is_complete": False, "fetched_at": row.fetched_at + timedelta(hours=1)}),
        ]), 0)
        rows, coverage = self.read()
        self.assertEqual(coverage, "partial")
        self.assertEqual(rows, [row])

    def test_partial_ingest_transaction_rolls_back(self):
        self.load(self.window[2:])
        good, bad = [self.fixture[day] for day in self.window[:2]]
        self.provider.daily.return_value = [good, bad.model_copy(update={"volume": -1})]
        with self.assertLogs(market_requests.log, level="ERROR"):
            self.assertEqual(self.read()[1], "partial")
        rows = self.store.daily("600519", "SSE", "sina_daily", at(self.window[0]), self.now)
        self.assertEqual(rows, [self.fixture[day] for day in self.window[2:]])
        self.clock.return_value += 31
        self.provider.daily.return_value = [good, bad]
        self.assertEqual(self.read()[1], "available")

    def test_fixture_indicators_restart_at_gap_then_equal_complete_reference(self):
        self.window = self.days
        self.calendar.return_value = frozenset(self.days)
        gap = self.days[70]
        self.load(day for day in self.days if day != gap)
        service = market.MarketService(self.store)
        start, end = at(self.days[60]), self.now
        with patch.multiple(market, _requests=self.requests, _history=self.provider):
            before = market.get_market_bars("600519", "1d", start, end, service)
            self.assertEqual(before.coverage, "partial")
            segments = (self.days[:70], self.days[71:])
            reference_by_time = {
                point["timestamp"]: point
                for segment in segments
                for point in calculate_indicators(self.fixture[day] for day in segment)
            }
            for row in before.items:
                point = reference_by_time[row.timestamp.isoformat()]
                self.assertEqual(row.indicators, {
                    key: float(value) if value is not None else None
                    for key, value in point.items() if key != "timestamp"
                })
            self.assertIsNotNone(before.items[0].indicators["ma60"])
            self.assertIsNone(before.items[10].indicators["ma5"])
            self.clock.return_value += 31
            self.provider.daily.return_value = [self.fixture[gap]]
            after = market.get_market_bars("600519", "1d", start, end, service)
        reference = calculate_indicators(self.fixture.values())[60:]
        self.assertEqual(after.coverage, "available")
        self.assertEqual(len(after.items), len(reference))
        for row, point in zip(after.items, reference):
            self.assertEqual(row.timestamp.isoformat(), point["timestamp"])
            self.assertEqual(row.indicators, {key: float(value) for key, value in point.items() if key != "timestamp"})

    def test_short_history_after_prewarm_gap_keeps_indicators_null(self):
        self.calendar.return_value = frozenset(self.days[-8:])
        self.load(self.window)
        with patch.multiple(market, _requests=self.requests, _history=self.provider):
            output = market.get_market_bars(
                "600519", "1d", at(self.window[-4]), self.now, market.MarketService(self.store),
            )
        self.assertEqual(output.coverage, "available")
        self.assertTrue(all(row.indicators["ma60"] is None and row.indicators["macd"] is None
                            and row.indicators["rsi24"] is None for row in output.items))
        self.assertIsNone(output.items[0].indicators["ma5"])

    def test_live_quote_adds_unfinished_bar_without_changing_coverage_or_history(self):
        today = date(2026, 12, 14)
        now = at(today, 10)
        as_of = now - timedelta(seconds=3)
        self.calendar.return_value = frozenset([*self.days, today])
        self.load(self.days)
        last = self.fixture[self.days[-1]]
        quote = QuoteSnapshot(
            **last.model_dump(exclude={"timestamp", "end_at", "adjustment", "source", "fetched_at", "as_of"}),
            timestamp=as_of, as_of=as_of, fetched_at=now, source="sina_quote", prev_close=last.close,
        )
        self.store.write([quote])
        service = market.MarketService(self.store)
        with patch.multiple(market, _requests=self.requests, _history=self.provider), \
             patch.object(market, "datetime", wraps=datetime) as clock, \
             patch.object(market, "market_session", return_value="trading"):
            clock.now.return_value = now
            result = market.get_market_bars("600519", "1d", at(self.days[60]), now, service)
            events = market.get_market_events("600519", "1d", self.store)
            clock.now.return_value = now + timedelta(seconds=91)
            expired = market.get_market_bars("600519", "1d", at(self.days[60]), now + timedelta(seconds=91), service)
        self.assertEqual(result.coverage, "partial")
        bar = result.items[-1]
        self.assertFalse(bar.is_complete)
        self.assertEqual((bar.timestamp, bar.as_of, bar.source), (at(today), as_of, "sina_quote"))
        for field in ("open", "high", "low", "close", "volume", "amount"):
            self.assertEqual(getattr(bar, field), float(getattr(quote, field)))
        self.assertTrue(all(value is None for value in bar.indicators.values()))
        self.assertIsNotNone(result.items[-2].indicators["ma60"])
        self.assertEqual(result.items[:-1], expired.items)
        self.assertEqual((events.status, events.events), ("partial", []))
        self.assertEqual(self.store.daily("600519", "SSE", "sina_daily", at(today), now), [])
