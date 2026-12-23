"""CP1 smoke test: python fetch_eastmoney_news.py 600519 --limit 15"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.adapters.eastmoney_news_adapter import EastmoneyNewsAdapter, EastmoneyNewsError


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取东方财富 A 股个股资讯（CP1）")
    parser.add_argument("stock_code", help="六位 A 股代码，例如 600519")
    parser.add_argument("--limit", type=int, default=15, help="最多抓取条数（1-100）")
    parser.add_argument("--no-snapshot", action="store_true", help="不保存 sample_raw.json")
    args = parser.parse_args()

    try:
        items, raw_response = EastmoneyNewsAdapter().fetch(args.stock_code, limit=args.limit)
    except (EastmoneyNewsError, ValueError) as exc:
        parser.error(str(exc))

    if not args.no_snapshot:
        snapshot = Path(__file__).parent / "data" / "sample_raw.json"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(raw_response, encoding="utf-8")
        print(f"原始响应已保存：{snapshot.relative_to(Path(__file__).parent)}")

    print(f"来源：东方财富个股资讯 | 股票代码：{items[0].stock_code if items else args.stock_code} | 返回：{len(items)} 条")
    for index, item in enumerate(items, start=1):
        print(json.dumps({"序号": index, **item.__dict__}, ensure_ascii=False, indent=2))
    if len(items) < min(args.limit, 10):
        print("提示：本次返回不足 10 条。可以提高 --limit，或稍后重试；接口可能受网络/IP 风控影响。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
