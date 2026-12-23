"""Load a saved Eastmoney JSONP response, clean it, and store it idempotently."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.adapters.eastmoney_news_adapter import parse_response
from app.services.intel_cleaner import prepare_items
from app.services.intel_store import DEFAULT_DB_PATH, IntelStore


def main() -> int:
    parser = argparse.ArgumentParser(description="从本地东方财富快照清洗并幂等入库（CP2）")
    parser.add_argument("--stock-code", default="600519", help="股票代码，默认 600519")
    parser.add_argument("--snapshot", type=Path, default=Path(__file__).parent / "data" / "sample_raw.json")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    response_text = args.snapshot.read_text(encoding="utf-8")
    raw_items = parse_response(response_text, args.stock_code, limit=100)
    prepared = prepare_items(raw_items)
    store = IntelStore(args.db)
    inserted, skipped = store.insert_items(prepared)
    print(f"股票代码：{args.stock_code} | 抓取快照：{len(raw_items)} 条 | 本次新增：{inserted} 条 | 重复跳过：{skipped} 条")
    print(f"数据库：{args.db.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
