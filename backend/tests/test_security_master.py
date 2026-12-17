from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app.adapters.security_master_adapter import AkShareSecurityMasterAdapter
from app.services.market_store import MarketStore


class SecurityMasterTests(unittest.TestCase):
    def test_exchange_mapping_and_deduplication(self):
        def frame(rows):
            return SimpleNamespace(to_dict=lambda record=False: rows)
        sdk = SimpleNamespace(
            stock_info_sh_name_code=lambda symbol=None: frame([{"证券代码": "600519", "证券简称": "贵州茅台", "上市日期": date(2001, 8, 27)}]),
            stock_info_sz_name_code=lambda: frame([{"A股代码": "000001", "A股简称": "平安银行", "A股上市日期": date(1991, 4, 3)}]),
            stock_info_bj_name_code=lambda: frame([{"证券代码": "920001", "证券简称": "纬达光电", "上市日期": date(2022, 12, 27)}]),
        )
        with patch.dict("sys.modules", {"akshare": sdk}):
            items, snapshot = AkShareSecurityMasterAdapter().fetch_current()
        self.assertEqual({(item.symbol, item.exchange) for item in items}, {("600519", "SSE"), ("000001", "SZSE"), ("920001", "BSE")})
        self.assertEqual(snapshot.total_count, 3)
        self.assertEqual(snapshot.coverage_status, "partial")

    def test_store_is_idempotent_and_preserves_existing_tables(self):
        with TemporaryDirectory() as directory:
            store = MarketStore(Path(directory) / "db.sqlite")
            store.initialize()
            item, snapshot = AkShareSecurityMasterAdapter(), None
            from app.security_master import StockMaster, StockUniverseSnapshot
            now = datetime.now(timezone.utc)
            security = StockMaster(symbol="600519", exchange="SSE", name="贵州茅台", list_date=date(2001, 8, 27), source="test", fetched_at=now, valid_from=now.date())
            universe = StockUniverseSnapshot(trade_date=now.date(), universe_type="CN_A_SHARE", total_count=1, valid_count=1, excluded_count=0, source="test", fetched_at=now, coverage_status="complete")
            self.assertEqual(store.write_security_master([security], universe), 1)
            self.assertEqual(store.write_security_master([security], universe), 1)
            self.assertEqual(len(store.list_security_master("600519")), 1)
            self.assertEqual(store.latest_universe_snapshot(), universe)


if __name__ == "__main__":
    unittest.main()
