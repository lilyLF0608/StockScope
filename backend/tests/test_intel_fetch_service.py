import sqlite3
import ssl
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

from app.adapters.eastmoney_news_adapter import RawIntelItem
from app.services.intel_fetch import IntelFetchService
from app.services.intel_scheduler import IntelScheduler
from app.services.intel_store import IntelStore
from app.services.source_retry import RetryExhaustedError, is_transient_error, retry_call


class FakeAdapter:
    def __init__(self, source, outcomes):
        self.source = source
        self.outcomes = list(outcomes)
        self.calls = 0

    def fetch(self, stock_code, limit=15):
        self.calls += 1
        outcome = self.outcomes[min(self.calls - 1, len(self.outcomes) - 1)]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome, "raw-response"


def item(code, source, title):
    return RawIntelItem(code, source, title, "raw snippet", f"https://example.com/{title}", "2026-12-08 12:00")


class IntelFetchServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "intel.db"
        self.store = IntelStore(self.db_path)
        self.service = IntelFetchService(self.store, retry_sleep=lambda _delay: None)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_all_sources_success_records_counts_and_durable_run(self):
        sources = [
            ("eastmoney_news", FakeAdapter("news", [[item("600519", "eastmoney_news", "news")]])),
            ("cninfo_announcement", FakeAdapter("cninfo", [[item("600519", "cninfo_announcement", "announcement")]])),
            ("tavily_search", FakeAdapter("tavily", [[item("600519", "tavily_search", "search")]])),
        ]
        result = self.service.run("600519", sources)
        self.assertEqual(result["status"], "success")
        self.assertEqual((result["fetched"], result["inserted"], result["skipped"]), (3, 3, 0))
        self.assertTrue(all(row["status"] == "success" for row in result["source_results"]))
        self.assertTrue(all(row["started_at"] and row["ended_at"] for row in result["source_results"]))
        stored_run = self.store.get_fetch_run(result["run_id"])
        self.assertEqual(stored_run["status"], "success")
        self.assertEqual(len(stored_run["source_results"]), 3)

    def test_one_source_failure_keeps_siblings_and_is_partial(self):
        sources = [
            ("eastmoney_news", FakeAdapter("news", [[item("600519", "eastmoney_news", "news")]])),
            ("cninfo_announcement", FakeAdapter("cninfo", [RuntimeError("upstream failed")])),
            ("tavily_search", FakeAdapter("tavily", [[item("600519", "tavily_search", "search")]])),
        ]
        result = self.service.run("600519", sources)
        statuses = {row["source"]: row["status"] for row in result["source_results"]}
        self.assertEqual(result["status"], "partial")
        self.assertEqual(statuses, {"eastmoney_news": "success", "cninfo_announcement": "failed", "tavily_search": "success"})
        self.assertEqual((result["fetched"], result["inserted"], result["skipped"]), (2, 2, 0))
        self.assertEqual(len(self.store.list_items("600519")), 2)

    def test_all_sources_fail_and_unconfigured_source_is_explicit(self):
        failures = [(name, FakeAdapter(name, [RuntimeError("offline")])) for name in ("eastmoney_news", "cninfo_announcement", "tavily_search")]
        failed = self.service.run("600519", failures)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual([row["status"] for row in failed["source_results"]], ["failed"] * 3)
        skipped = self.service.run("600519", [("eastmoney_news", None, "not configured")])
        self.assertEqual(skipped["status"], "skipped")
        self.assertEqual(skipped["source_results"][0]["status"], "skipped")
        self.assertEqual(skipped["source_results"][0]["error"], "not configured")

    def test_partial_item_cleaning_is_reported_without_losing_valid_items(self):
        adapter = FakeAdapter("news", [[item("600519", "eastmoney_news", "valid"), item("INVALID", "eastmoney_news", "bad")]])
        result = self.service.run("600519", [("eastmoney_news", adapter)])
        source = result["source_results"][0]
        self.assertEqual((result["status"], source["status"]), ("partial", "partial"))
        self.assertEqual((source["fetched"], source["inserted"], source["skipped"]), (2, 1, 0))
        self.assertEqual(len(self.store.list_items("600519")), 1)

    def test_repeat_fetch_counts_existing_rows_as_skipped_not_new(self):
        adapter = FakeAdapter("news", [[item("600519", "eastmoney_news", "same")]])
        first = self.service.run("600519", [("eastmoney_news", adapter)])
        second = self.service.run("600519", [("eastmoney_news", adapter)])
        self.assertEqual((first["inserted"], first["skipped"]), (1, 0))
        self.assertEqual((second["fetched"], second["inserted"], second["skipped"]), (1, 0, 1))

    def test_transient_errors_retry_with_backoff_and_record_attempts(self):
        transient = URLError(ConnectionResetError("connection reset"))
        adapter = FakeAdapter("news", [transient, [item("600519", "eastmoney_news", "recovered")]])
        result = self.service.run("600519", [("eastmoney_news", adapter)])
        source = result["source_results"][0]
        self.assertEqual((source["status"], source["retries"], source["fetched"]), ("success", 1, 1))
        self.assertEqual(adapter.calls, 2)

    def test_transient_retry_exhaustion_is_bounded_and_preserves_retry_count(self):
        adapter = FakeAdapter("news", [TimeoutError("read timeout")])
        result = self.service.run("600519", [("eastmoney_news", adapter)])
        source = result["source_results"][0]
        self.assertEqual(result["status"], "failed")
        self.assertEqual(source["retries"], 2)
        self.assertEqual(adapter.calls, 3)
        self.assertIn("TimeoutError", source["error"])

    def test_retryable_http_statuses_and_nonretryable_status(self):
        for status in (429, 502, 503):
            error = HTTPError("https://example.com", status, "transient", {}, None)
            self.assertTrue(is_transient_error(error))
        permanent = HTTPError("https://example.com", 403, "forbidden", {}, None)
        self.assertFalse(is_transient_error(permanent))
        ssl_eof = URLError(ssl.SSLError("UNEXPECTED_EOF_WHILE_READING"))
        self.assertTrue(is_transient_error(ssl_eof))
        sleeps = []
        for status in (429, 502, 503):
            attempts = []
            def op(status=status):
                attempts.append(1)
                if len(attempts) == 1:
                    raise HTTPError("https://example.com", status, "busy", {}, None)
                return "ok"
            value, retries = retry_call(op, source="test", stock_code="600519", sleep=sleeps.append)
            self.assertEqual((value, retries, len(attempts)), ("ok", 1, 2))
        self.assertEqual(sleeps, [0.25, 0.25, 0.25])

    def test_additive_audit_schema_preserves_existing_intel_rows(self):
        connection = sqlite3.connect(self.db_path)
        with connection:
            connection.execute("INSERT INTO stock_intel (stock_code,source,title,raw_content,clean_content,url,content_hash,published_at,fetched_at) VALUES (?,?,?,?,?,?,?,?,?)", (
                "600519", "eastmoney_news", "historical", "raw", "clean", "https://example.com", "historical-hash", "2026-12-01 10:00", "2026-12-01T02:00:00+00:00",
            ))
        connection.close()
        IntelStore(self.db_path)
        self.assertEqual(len(self.store.list_items("600519")), 1)
        connection = sqlite3.connect(self.db_path)
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        connection.close()
        self.assertIn("intel_fetch_runs", tables)
        self.assertIn("intel_fetch_sources", tables)

    def test_scheduler_uses_same_service_and_persists_per_source_run(self):
        scheduler = IntelScheduler()
        scheduler.stock_codes = ["600519"]
        scheduler._store = self.store
        scheduler._eastmoney = FakeAdapter("news", [[item("600519", "eastmoney_news", "scheduled news")]])
        scheduler._cninfo = FakeAdapter("cninfo", [RuntimeError("cninfo unavailable")])
        scheduler._fetch_service = IntelFetchService(self.store, retry_sleep=lambda _delay: None)
        inserted = scheduler.run_once()
        self.assertEqual(inserted, 1)
        self.assertEqual(scheduler.last_status, "partial")
        run = self.store.get_fetch_run(scheduler.last_run_id)
        self.assertEqual(run["trigger"], "scheduled")
        statuses = {row["source"]: row["status"] for row in run["source_results"]}
        self.assertEqual(statuses, {"eastmoney_news": "success", "cninfo_announcement": "failed", "tavily_search": "skipped"})
        self.assertIn("cninfo unavailable", scheduler.last_error)


if __name__ == "__main__":
    unittest.main()
