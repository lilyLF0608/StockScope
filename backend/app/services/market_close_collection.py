"""Collect a dated full-universe closing snapshot from the existing Sina quote feed."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request

from app.adapters.market_data_adapter import _http_quote
from app.market_models import DailyBar, SHANGHAI
from app.services.intel_store import DEFAULT_DB_PATH
from app.services.market_requests import DAILY_CLOSE, DAILY_OPEN, trading_dates
from app.services.market_store import MarketStore


PREFIX = {"SSE": "sh", "SZSE": "sz", "BSE": "bj"}
QUOTE_URL = "https://hq.sinajs.cn/list="


def parse_close(line, day, fetched_at, identities):
    match = re.fullmatch(r'var hq_str_((?:sh|sz|bj)\d{6})="([^"]*)";', line.strip())
    if not match or match[1] not in identities:
        raise ValueError("unrecognized_symbol")
    fields = match[2].split(",")
    if len(fields) < 33 or not fields[0]:
        raise ValueError("empty_quote")
    if fields[30] != str(day):
        raise ValueError("quote_date_mismatch")
    if fields[31] < "15:00:00" or fields[32] != "00":
        raise ValueError("unconfirmed_close_or_status")
    if int(fields[8]) <= 0:
        raise ValueError("no_traded_volume")
    symbol, exchange = identities[match[1]]
    return DailyBar(symbol=symbol, exchange=exchange, source="sina_close_daily",
                    timestamp=datetime.combine(day, DAILY_OPEN, SHANGHAI),
                    end_at=datetime.combine(day, DAILY_CLOSE, SHANGHAI),
                    fetched_at=fetched_at, as_of=None, is_complete=True,
                    open=fields[1], high=fields[4], low=fields[5], close=fields[3],
                    volume=fields[8], amount=fields[9], raw_volume_unit="share",
                    raw_amount_unit="CNY", raw_fields={"body": line, "prev_close": fields[2]})


def collect(universe_path: Path, store: MarketStore, output: Path):
    universe_bytes = universe_path.read_bytes()
    manifest = json.loads(universe_bytes)
    observed = datetime.now(SHANGHAI)
    day = observed.date()
    if day not in trading_dates() or observed.time() < DAILY_CLOSE or manifest["snapshot"]["trade_date"] != str(day):
        raise ValueError("collection requires the current completed trading day and its dated membership")
    identities = {PREFIX[item["exchange"]] + item["symbol"]: (item["symbol"], item["exchange"]) for item in manifest["items"]}
    if len(identities) != manifest["snapshot"]["total_count"]:
        raise ValueError("manifest membership differs from its declared count")
    output.mkdir(parents=True, exist_ok=False)
    symbols = sorted(identities)
    bars, failures, files = [], [], []
    seen = set()
    for offset in range(0, len(symbols), 100):
        batch = symbols[offset:offset + 100]
        request = Request(QUOTE_URL + ",".join(batch), headers={"Referer": "https://finance.sina.com.cn/"})
        try:
            payload = _http_quote(request, 10)
        except OSError as error:
            failures.extend((symbol, type(error).__name__) for symbol in batch)
            continue
        stamp = datetime.now(timezone.utc)
        filename = f"sina-{offset // 100:03}.txt"
        (output / filename).write_bytes(payload)
        files.append({"file": filename, "sha256": hashlib.sha256(payload).hexdigest(),
                      "url": request.full_url, "fetched_at": stamp.isoformat()})
        received = set()
        for line in payload.decode("gb18030", errors="replace").splitlines():
            key = line.partition("=")[0].removeprefix("var hq_str_").strip()
            if key not in batch or key in received:
                continue
            received.add(key)
            try:
                bars.append(parse_close(line, day, stamp, identities))
                seen.add(key)
            except ValueError as error:
                reason = str(error) if re.fullmatch(r"[a-z_]+", str(error)) else "invalid_ohlcv"
                failures.append((key, reason))
        failures.extend((key, "not_returned") for key in set(batch) - received)
    store.write(bars)
    audit = {"trade_date": str(day), "source": "sina_close_daily", "universe_count": len(symbols),
             "universe_sha256": hashlib.sha256(universe_bytes).hexdigest(), "valid_count": len(seen),
             "missing_count": len(symbols) - len(seen), "coverage_ratio": len(seen) / len(symbols),
             "missing_reasons": dict(Counter(reason for _, reason in failures)), "missing": sorted(failures),
             "files": files, "calculated_at": datetime.now(timezone.utc).isoformat()}
    (output / "coverage.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return {key: value for key, value in audit.items() if key not in ("files", "missing")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("universe", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.universe, MarketStore(DEFAULT_DB_PATH), args.output)))
