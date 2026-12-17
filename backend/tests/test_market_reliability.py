from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.adapters.market_data_adapter import parse_sina_daily
from app.market_models import DailyBar, SHANGHAI
from app.routers import market
from app.services.market_store import MarketStore

FIXTURE = json.loads((Path(__file__).parent / "fixtures/stage4_market_reliability.json").read_text(encoding="utf8"))
INDEXES = [DailyBar.model_validate({**row, "raw_fields": json.loads(row["raw_fields"])}) for row in FIXTURE["indexes"]]
NOW = datetime(2026, 12, 13, 22, tzinfo=SHANGHAI)
BANK = [parse_sina_daily({**row, "date": row["timestamp"][:10]}, "000001", "SZSE", NOW)
        for row in FIXTURE["bank_daily"]]
CALENDAR = frozenset([date(2026, 6, 15), date(2026, 12, 14)] +
                     [row.timestamp.astimezone(SHANGHAI).date() for row in BANK])


class FrozenClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


class MarketReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.multiple(market, datetime=FrozenClock,
                                        trading_dates=lambda: CALENDAR, market_data_enabled=lambda: False))

    def store(self, rows):
        directory = self.enterContext(TemporaryDirectory())
        store = MarketStore(Path(directory) / "test.db")
        store.initialize()
        store.write(rows)
        return store

    def test_index_common_date_weekend_and_verified_returns(self):
        result = market.get_market_environment(self.store(INDEXES))
        self.assertEqual(result.status, "available")
        for item, pct in zip(result.indexes, (-0.646369, -1.025836, -0.677131, -0.955410)):
            self.assertEqual((item.status, item.trade_date), ("available", date(2026, 12, 11)))
            self.assertAlmostEqual(item.return_pct, pct, places=6)
            self.assertLess(item.change, 0)

    def test_index_missing_latest_previous_internal_and_unfinished(self):
        for code, day, unfinished in (("399001", 11, False), ("399006", 10, False),
                                      ("000300", 8, False), ("399001", 11, True)):
            with self.subTest(code=code, day=day, unfinished=unfinished):
                rows = [row for row in INDEXES if not (row.symbol == code and row.timestamp.day == day
                                                       and row.timestamp.month == 12)]
                if unfinished:
                    target = next(row for row in INDEXES if row.symbol == code and row.timestamp.day == day
                                  and row.timestamp.month == 12)
                    rows.append(target.model_copy(update={"is_complete": False}))
                result = market.get_market_environment(self.store(rows))
                item = next(item for item in result.indexes if item.symbol[2:] == code)
                self.assertEqual((result.status, item.status, item.return_pct, item.change),
                                 ("partial", "partial", None, None))
                self.assertEqual(item.trade_date.day, 10 if day == 11 else 11)
                self.assertIsNotNone(item.latest_close)

    def test_index_stale_and_calendar_unknown_keep_historical_price(self):
        store = self.store(INDEXES)
        for now, calendar in ((NOW + timedelta(days=1), CALENDAR), (NOW, frozenset())):
            with patch.object(FrozenClock, "now", side_effect=lambda tz: now.astimezone(tz)), patch.object(
                market, "trading_dates", return_value=calendar,
            ):
                result = market.get_market_environment(store)
                self.assertEqual(result.status, "partial")
                self.assertTrue(all(item.return_pct is None and item.latest_close > 0 for item in result.indexes))

    def test_index_invalid_previous_price_blocks_return(self):
        store = self.store(INDEXES)
        read = store.daily
        def invalid_previous(*args):
            rows = read(*args)
            if args[0] == "399006":
                rows[-2] = rows[-2].model_copy(update={"close": Decimal(0)})
            return rows
        with patch.object(store, "daily", side_effect=invalid_previous):
            result = market.get_market_environment(store)
        self.assertEqual((result.status, result.indexes[-1].return_pct), ("partial", None))

    def test_daily_four_directions_and_flat_archive(self):
        response = market.get_market_events("000001", "1d", self.store(BANK))
        self.assertEqual(response.status, "available")
        self.assertEqual({item["event_type"] for item in response.events},
                         {"volume_up", "volume_down", "volume_shrink_up", "volume_shrink_down"})
        by_time = {row.timestamp: row for row in BANK}
        for item in response.events:
            row = by_time[datetime.fromisoformat(item["timestamp"])]
            evidence = item["evidence"]
            self.assertNotEqual(row.timestamp.astimezone(SHANGHAI).date(), date(2026, 8, 13))
            self.assertNotEqual(evidence["previous_close"], evidence["close"])
            self.assertEqual(evidence["volume"], row.volume)
            self.assertEqual(datetime.fromisoformat(item["event_time"]), row.end_at)
            self.assertGreaterEqual(datetime.fromisoformat(item["available_at"]), row.end_at)

    def test_flat_with_high_and_low_volume_and_unknown_previous(self):
        row = BANK[-1]
        for volume in (20, 200):
            changed = row.model_copy(update={"volume": volume})
            for previous in (row.close, None):
                self.assertIsNone(market._intelligence.volume_event(changed, [100] * 20, previous, interval="1d"))

    def test_daily_guards_gap_incomplete_zero_insufficient_and_other_source(self):
        for date_index, replacement in ((20, None), (-2, {"is_complete": False}), (-3, {"volume": 0}),
                                        (40, {"source": "other_provider"}), (1, None)):
            with self.subTest(date_index=date_index, replacement=replacement):
                rows = list(BANK)
                original = rows.pop(date_index)
                if replacement:
                    rows.append(original.model_copy(update=replacement))
                response = market.get_market_events("000001", "1d", self.store(rows))
                self.assertEqual((response.status, response.events), ("partial", []))
        response = market.get_market_events("000001", "1d", self.store(BANK[-20:]))
        self.assertEqual((response.status, response.events), ("partial", []))

    def test_archived_flat_minute_is_disabled_without_store_read(self):
        self.assertEqual(FIXTURE["bank_flat_minute"]["timestamp"], "2026-12-07T05:10:00Z")
        store = self.store([])
        with patch.object(store, "minutes", side_effect=AssertionError("minute events disabled")):
            result = market.get_market_events("000001", "5m", store)
        self.assertEqual((result.status, result.events), ("unavailable", []))
