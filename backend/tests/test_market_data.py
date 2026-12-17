from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pydantic import ValidationError

from app.adapters.market_data_adapter import (
    MarketSourceError, SinaHistoryAdapter, WebQuoteAdapter, parse_quote, parse_sina_daily, parse_sina_minute,
)
from app.market_models import DailyBar, QuoteSnapshot, SHANGHAI
from app.services.market_service import MarketService
from app.services.market_requests import MarketRequests
from app.services.market_store import MarketStore


SAMPLES = json.loads((Path(__file__).parent / "fixtures" / "market_report_samples.json").read_text(encoding="utf-8"))
HISTORY_FETCHED = datetime.fromisoformat("2026-12-12T16:45:00+08:00")
QUOTE_NOW = datetime.fromisoformat("2026-12-12T17:46:09+08:00")


def identity(code):
    return code[2:], "SSE" if code.startswith("sh") else "SZSE"


def quote_sample(index=0):
    sample = SAMPLES["quotes"][index]
    return parse_quote(sample["source"], sample["body"], *identity(sample["code"]), datetime.fromisoformat(sample["fetched_at"]))


def history_samples(kind, parser):
    return [parser(sample["fields"], *identity(sample["code"]), HISTORY_FETCHED) for sample in SAMPLES[kind]]


class MarketDataTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / "test.db"
        self.store = MarketStore(self.db_path)
        self.store.initialize()
        self.service = MarketService(self.store)

    def test_real_report_samples_round_trip_and_deduplicate(self):
        daily = history_samples("daily", parse_sina_daily)
        minute = history_samples("minute", parse_sina_minute)
        quotes = [quote_sample(index) for index in range(4)]
        self.assertEqual(self.store.write([*daily, *minute, *quotes]), 20)
        self.assertEqual(self.store.write([*daily, *minute, *quotes]), 0)
        start = datetime(2026, 10, 15, tzinfo=SHANGHAI)
        for symbol, exchange in (("600519", "SSE"), ("000001", "SZSE")):
            self.assertEqual(self.store.daily(symbol, exchange, "sina_daily", start, HISTORY_FETCHED),
                             [bar for bar in daily if bar.symbol == symbol])
            self.assertEqual(self.store.minutes(symbol, exchange, "sina_minute", 5, start, HISTORY_FETCHED),
                             [bar for bar in minute if bar.symbol == symbol])
        self.assertEqual(self.store.daily("600519", "SSE", "sina_daily", daily[0].timestamp, daily[1].timestamp), daily[:1])
        self.assertEqual(minute[0].timestamp.astimezone(SHANGHAI).strftime("%H:%M"), "14:50")
        self.assertIsNone(minute[0].as_of)
        self.assertEqual(minute[0].amount, Decimal("330519682.2109"))
        self.assertEqual(minute[0].raw_fields["amount"], "330519682.2109")
        self.assertEqual(quotes[1].volume, 175003913)
        self.assertEqual(quotes[3].volume, 175003900)
        self.assertEqual(quotes[1].amount, quotes[3].amount)
        self.assertEqual(quotes[3].raw_fields["37"], "211212")
        for quote in quotes:
            self.assertEqual(self.store.latest_quote(quote.symbol, quote.exchange, source=quote.source), quote)

    def test_updates_preserve_newer_final_and_independent_source_rows(self):
        sample = SAMPLES["daily"][3]
        provisional = parse_sina_daily(sample["fields"], *identity(sample["code"]),
                                       datetime(2026, 12, 11, 14, tzinfo=SHANGHAI))
        final = parse_sina_daily(sample["fields"], *identity(sample["code"]), HISTORY_FETCHED)
        other_source = DailyBar.model_validate({**final.model_dump(), "source": "another_source"})
        late_partial = DailyBar.model_validate({
            **provisional.model_dump(), "fetched_at": HISTORY_FETCHED + timedelta(seconds=1),
        })
        self.assertFalse(provisional.is_complete)
        self.assertEqual(self.store.write([provisional, final, other_source]), 3)
        self.assertEqual(self.store.write([provisional, late_partial]), 0)
        self.assertEqual(self.store.daily("600519", "SSE", "sina_daily", provisional.timestamp, HISTORY_FETCHED), [final])
        self.assertEqual(self.store.daily("600519", "SSE", "another_source", provisional.timestamp, HISTORY_FETCHED), [other_source])
        original, backup = quote_sample(), quote_sample(2)
        revision = QuoteSnapshot.model_validate({**original.model_dump(), "fetched_at": QUOTE_NOW})
        concurrent_source = QuoteSnapshot.model_validate({
            **backup.model_dump(), "as_of": original.as_of, "timestamp": original.timestamp,
        })
        self.assertEqual(self.store.write([original, backup, revision, original, concurrent_source]), 4)
        self.assertEqual(self.store.latest_quote("600519", "SSE", source="sina_quote"), revision)
        self.assertEqual(self.store.latest_quote("600519", "SSE", source="tencent_quote"), backup)
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM stock_quote_snapshots").fetchone()[0], 3)

    def test_invalid_rows_and_transaction_rollback(self):
        daily = history_samples("daily", parse_sina_daily)[0]
        for changes in ({"timestamp": "2026-11-02T09:30:00"}, {"high": "1"}, {"volume": "-1"}):
            with self.assertRaises(ValidationError):
                DailyBar.model_validate({**daily.model_dump(), **changes})
        malformed = daily.model_copy(update={"amount": Decimal("-1")})
        with self.assertRaises(ValidationError):
            self.store.write([daily, malformed])
        self.assertEqual(self.store.daily("600519", "SSE", "sina_daily", daily.timestamp, HISTORY_FETCHED), [])
        minute = SAMPLES["minute"][0]
        with self.assertRaises(ValidationError):
            parse_sina_minute({**minute["fields"], "day": "2026-10-15 13:00:00"},
                              *identity(minute["code"]), HISTORY_FETCHED)

    def test_quote_freshness_and_fallback(self):
        stale, backup_quote = quote_sample(), quote_sample(2)
        # Use the real payload times, with a same-session clock local to the sample.
        observed = backup_quote.as_of + timedelta(seconds=1)
        response = QuoteSnapshot.model_validate({**backup_quote.model_dump(), "fetched_at": observed})
        prior = QuoteSnapshot.model_validate({**stale.model_dump(), "fetched_at": observed})
        primary, backup = Mock(), Mock()
        primary.quote.return_value = prior
        backup.quote.return_value = response
        result = self.service.fresh_quote("600519", "SSE", primary, backup,
                                          max_age=timedelta(seconds=60), clock=lambda: observed)
        self.assertEqual(result, response)
        self.assertEqual(self.store.latest_quote("600519", "SSE", source="sina_quote"), prior)
        primary.quote.return_value = response
        backup.reset_mock()
        self.assertEqual(self.service.fresh_quote("600519", "SSE", primary, backup,
                                                  max_age=timedelta(seconds=60), clock=lambda: observed), response)
        backup.quote.assert_not_called()
        primary.quote.side_effect = MarketSourceError("provider unavailable")
        self.assertIsNone(self.service.fresh_quote("600519", "SSE", primary, backup,
                                                  max_age=timedelta(days=2), clock=lambda: QUOTE_NOW))

    def test_non_market_source_exception_also_uses_backup(self):
        primary, backup = Mock(), Mock()
        primary.quote.side_effect = RuntimeError("unexpected provider failure")
        original = quote_sample(2)
        observed = original.as_of + timedelta(seconds=1)
        backup.quote.return_value = original.model_copy(update={"fetched_at": observed})
        self.assertEqual(
            self.service.fresh_quote("600519", "SSE", primary, backup,
                                     max_age=timedelta(seconds=60), clock=lambda: observed),
            backup.quote.return_value,
        )

    def test_quote_transport_and_invalid_payload(self):
        sample = SAMPLES["quotes"][0]
        transport = Mock(return_value=sample["body"].encode("gb18030"))
        adapter = WebQuoteAdapter("sina_quote", transport)
        result = adapter.quote("600519", "SSE")
        request, timeout = transport.call_args.args
        self.assertEqual(request.full_url, "https://hq.sinajs.cn/list=sh600519")
        self.assertEqual(request.get_header("Referer"), "https://finance.sina.com.cn/")
        self.assertEqual(transport.call_count, 1)
        self.assertGreater(timeout, 0)
        self.assertEqual(result.raw_fields["body"], sample["body"])
        for body in ('var hq_str_sh600519="";', sample["body"].replace("sh600519", "sz000001")):
            with self.assertRaises(MarketSourceError):
                parse_quote("sina_quote", body, "600519", "SSE", QUOTE_NOW)

    def test_offline_mode_blocks_upstream_before_provider_call(self):
        provider_call = Mock()
        with patch.dict(os.environ, {"STOCKSCOPE_MARKET_DATA_ENABLED": "false"}):
            with self.assertRaises(MarketSourceError):
                MarketRequests().upstream("sina_history", provider_call)
        provider_call.assert_not_called()

    def test_history_provider_contract_and_service_ingestion(self):
        def frame(kind):
            rows = [sample["fields"] for sample in SAMPLES[kind] if sample["code"] == "sz000001"]
            if kind == "daily":
                rows = [{**row, "date": date.fromisoformat(row["date"]), "volume": float(row["volume"])} for row in rows]
            return SimpleNamespace(to_dict=Mock(return_value=rows))

        daily = Mock(return_value=frame("daily"))
        minutes = Mock(return_value=frame("minute"))
        sdk = SimpleNamespace(stock_zh_a_hist_sina=daily, stock_zh_a_hist_min_sina=minutes)
        with patch.dict(sys.modules, {"akshare": sdk}):
            provider = SinaHistoryAdapter()
            self.assertEqual(self.service.refresh_daily(provider, "000001", "SZSE", date(2026, 11, 1), date(2026, 12, 12)), 4)
            self.assertEqual(self.service.refresh_minutes(provider, "000001", "SZSE"), 4)
        daily.assert_called_once_with(symbol="sz000001", period="daily", start_date="20261101", end_date="20261212", adjust="")
        minutes.assert_called_once_with(symbol="sz000001", period="5", adjust="")

    def test_existing_intel_database_copy(self):
        original = Path(__file__).resolve().parents[1] / "data" / "stock_intel.db"
        if not original.is_file():
            self.skipTest("local intel database absent")
        destination = self.db_path.with_name("intel_copy.db")
        with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(destination)) as copy:
                source.backup(copy)

        def intel_state():
            tables = ("stock_intel", "intel_fetch_runs", "intel_fetch_sources")
            with closing(sqlite3.connect(destination)) as connection:
                ddl = connection.execute("SELECT sql FROM sqlite_master WHERE tbl_name IN (?, ?, ?) ORDER BY name", tables).fetchall()
                rows = [connection.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall() for table in tables]
                return ddl, rows

        before = intel_state()
        store = MarketStore(destination)
        store.initialize()
        store.initialize()
        self.assertEqual(store.write([quote_sample(), *history_samples("daily", parse_sina_daily)]), 9)
        self.assertEqual(intel_state(), before)
