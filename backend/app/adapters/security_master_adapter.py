"""Scoped adapters for exchange-published A-share lists."""

from datetime import date, datetime, timezone
from typing import Any

from app.security_master import StockMaster, StockUniverseSnapshot


class SecurityMasterSourceError(RuntimeError):
    pass


class AkShareSecurityMasterAdapter:
    source = "akshare_exchange_lists"

    @staticmethod
    def _date(value: Any) -> date | None:
        if value is None or str(value) in ("NaT", "nan", "None", ""):
            return None
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value)[:10])

    def fetch_current(self) -> tuple[list[StockMaster], StockUniverseSnapshot]:
        try:
            from akshare import stock_info_bj_name_code, stock_info_sh_name_code, stock_info_sz_name_code
            frames = [
                ("SSE", stock_info_sh_name_code(), "证券代码", "证券简称", "上市日期"),
                ("SSE", stock_info_sh_name_code(symbol="\u79d1\u521b\u677f"), "证券代码", "证券简称", "上市日期"),
                ("SZSE", stock_info_sz_name_code(), "A股代码", "A股简称", "A股上市日期"),
                ("BSE", stock_info_bj_name_code(), "证券代码", "证券简称", "上市日期"),
            ]
        except Exception as exc:
            raise SecurityMasterSourceError("exchange stock list source unavailable") from exc
        fetched_at = datetime.now(timezone.utc)
        result: dict[tuple[str, str], StockMaster] = {}
        for exchange, frame, code_col, name_col, date_col in frames:
            for row in frame.to_dict("records"):
                code = str(row.get(code_col, "")).split(".")[0].zfill(6)
                name = str(row.get(name_col, "")).strip()
                if len(code) != 6 or not code.isdigit() or not name:
                    continue
                key = (exchange, code)
                result[key] = StockMaster(symbol=code, exchange=exchange, name=name,
                    list_date=self._date(row.get(date_col)), delist_date=None,
                    listing_status="listed", st_status="unknown", source=self.source,
                    fetched_at=fetched_at, valid_from=fetched_at.date(), status="available")
        items = list(result.values())
        snapshot = StockUniverseSnapshot(trade_date=fetched_at.date(), universe_type="CN_A_SHARE",
            total_count=len(items), valid_count=len(items), excluded_count=0, source=self.source,
            fetched_at=fetched_at, coverage_status="partial" if items else "unavailable")
        return items, snapshot
