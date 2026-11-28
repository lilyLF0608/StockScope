"""Deterministic local mock data for A-share stocks and mainland indices."""

from __future__ import annotations

import hashlib
import random
from datetime import date, datetime, time, timedelta, timezone
from typing import Any


PRESETS: dict[str, dict[str, Any]] = {
    "600519": {"name": "贵州茅台", "exchange": "SSE", "base": 1528.60, "pe": 25.4, "shares": 1_256_000_000, "aliases": ["茅台", "guizhoumaotai", "maotai"]},
    "300750": {"name": "宁德时代", "exchange": "SZSE", "base": 286.30, "pe": 19.8, "shares": 4_400_000_000, "aliases": ["宁王", "ningdeshidai", "ningde"]},
    "601318": {"name": "中国平安", "exchange": "SSE", "base": 51.20, "pe": 8.9, "shares": 18_210_000_000, "aliases": ["平安", "zhongguopingan", "pingan"]},
    "000333": {"name": "美的集团", "exchange": "SZSE", "base": 76.80, "pe": 13.2, "shares": 7_000_000_000, "aliases": ["美的", "meidi", "meidejituan"]},
    "000001": {"name": "平安银行", "exchange": "SZSE", "base": 11.30, "pe": 5.6, "shares": 19_400_000_000, "aliases": ["平安银行", "pinganyinhang"]},
    "SH000001": {"name": "上证指数", "exchange": "SSE", "base": 3386.20, "pe": 15.0, "shares": 15_000_000_000, "aliases": ["上证", "shangzheng", "shangzhengzhishu"]},
    "SZ399001": {"name": "深证成指", "exchange": "SZSE", "base": 10842.50, "pe": 23.0, "shares": 2_000_000_000, "aliases": ["深证", "shenzhenchengzhi", "chengzhi"]},
}

_PREFIX_EXCHANGE = {
    "SSE": ("600", "601", "603", "605", "688", "689"),
    "SZSE": ("000", "001", "002", "003", "300", "301"),
    "BSE": ("4", "8", "92"),
}


class InvalidSymbolError(ValueError):
    pass


class UnknownSymbolError(LookupError):
    pass


class MockDataAdapter:
    """Creates repeatable OHLCV series using per-symbol seeded random streams."""

    def search(self, query: str) -> list[dict[str, str]]:
        normalized = query.strip().casefold()
        matches = []
        for symbol in PRESETS:
            item = self._instrument(symbol)
            haystack = [symbol.casefold(), item["name"].casefold(), *item["aliases"]]
            if not normalized or any(normalized in term.casefold() for term in haystack):
                matches.append(self._search_item(item))
        if normalized and self._is_valid_symbol(query.strip().upper()):
            symbol = query.strip().upper()
            if symbol not in PRESETS and not symbol.startswith(("SH", "SZ")):
                matches.insert(0, self._search_item(self._instrument(symbol)))
        return matches

    def quote(self, raw_symbol: str) -> dict[str, Any]:
        symbol = self._normalize(raw_symbol)
        daily = self._daily_series(symbol)
        latest = daily[-1]
        previous_close = daily[-2]["close"]
        price = latest["close"]
        change = round(price - previous_close, 2)
        change_pct = round(change / previous_close * 100, 2)
        instrument = self._instrument(symbol)
        market_cap = round(price * instrument["shares"], 2)
        return {
            "symbol": symbol,
            "name": instrument["name"],
            "market": instrument["market"],
            "exchange": instrument["exchange"],
            "price": price,
            "change": change,
            "change_pct": change_pct,
            "open": latest["open"],
            "prev_close": previous_close,
            "high": latest["high"],
            "low": latest["low"],
            "volume": latest["volume"],
            "turnover": round(price * latest["volume"], 2),
            "pe": instrument["pe"],
            "market_cap": market_cap,
            "is_mock": True,
            "data_source": "mock",
            "timestamp": datetime.combine(
                date.fromisoformat(latest["time"]), time(15, 0),
                tzinfo=timezone(timedelta(hours=8)),
            ).isoformat(),
        }

    def history(self, raw_symbol: str, range_name: str) -> dict[str, Any]:
        symbol = self._normalize(raw_symbol)
        if range_name not in {"1D", "5D", "1M", "1Y"}:
            raise ValueError("range must be one of 1D, 5D, 1M, 1Y")
        daily = self._daily_series(symbol)
        if range_name == "1D":
            points = self._intraday_series(symbol, daily[-1])
        else:
            count = {"5D": 5, "1M": 20, "1Y": 240}[range_name]
            points = daily[-count:]
        return {"symbol": symbol, "range": range_name, "points": points}

    def _normalize(self, raw_symbol: str) -> str:
        symbol = raw_symbol.strip().upper()
        if not self._is_valid_symbol(symbol):
            raise InvalidSymbolError("请输入有效的 A 股代码（6 位代码）或指数代码（SH000001、SZ399001）")
        if symbol not in PRESETS and symbol.startswith(("SH", "SZ")):
            raise UnknownSymbolError(f"暂不支持指数代码 {symbol}")
        return symbol

    @staticmethod
    def _is_valid_symbol(symbol: str) -> bool:
        if symbol in {"SH000001", "SZ399001"}:
            return True
        if len(symbol) == 8 and symbol.isascii() and symbol.startswith(("SH", "SZ")) and symbol[2:].isdigit():
            return True
        if len(symbol) != 6 or not symbol.isascii() or not symbol.isdigit():
            return False
        return any(symbol.startswith(prefix) for prefixes in _PREFIX_EXCHANGE.values() for prefix in prefixes)

    def _instrument(self, symbol: str) -> dict[str, Any]:
        if symbol in PRESETS:
            preset = PRESETS[symbol]
            market = "INDEX" if symbol in {"SH000001", "SZ399001"} else "CN_A"
            return {"symbol": symbol, "name": preset["name"], "market": market,
                    "exchange": preset["exchange"], "base": preset["base"],
                    "pe": preset["pe"], "shares": preset["shares"], "aliases": preset["aliases"]}
        if not self._is_valid_symbol(symbol):
            raise InvalidSymbolError("请输入有效的 A 股股票代码")
        exchange = next(name for name, prefixes in _PREFIX_EXCHANGE.items() if symbol.startswith(prefixes))
        seed = int.from_bytes(hashlib.sha256(symbol.encode("ascii")).digest()[:8], "big")
        rng = random.Random(seed)
        return {"symbol": symbol, "name": f"模拟标的 {symbol}", "market": "CN_A",
                "exchange": exchange, "base": round(rng.uniform(8, 180), 2),
                "pe": round(rng.uniform(6, 45), 2), "shares": rng.randint(300_000_000, 8_000_000_000),
                "aliases": []}

    @staticmethod
    def _search_item(instrument: dict[str, Any]) -> dict[str, str]:
        return {key: instrument[key] for key in ("symbol", "name", "market", "exchange")}

    def _daily_series(self, symbol: str) -> list[dict[str, Any]]:
        instrument = self._instrument(symbol)
        digest = hashlib.sha256(("stockscope-mock-v1:" + symbol).encode("utf-8")).digest()
        rng = random.Random(int.from_bytes(digest[:8], "big"))
        dates: list[date] = []
        day = date(2026, 11, 27)
        while len(dates) < 240:
            if day.weekday() < 5:
                dates.append(day)
            day -= timedelta(days=1)
        dates.reverse()
        price = instrument["base"] * rng.uniform(0.88, 1.12)
        result = []
        for trading_day in dates:
            open_price = max(0.01, round(price * rng.uniform(0.985, 1.015), 2))
            close = max(0.01, round(open_price * rng.uniform(0.975, 1.025), 2))
            high = round(max(open_price, close) * rng.uniform(1.0005, 1.025), 2)
            low = round(min(open_price, close) * rng.uniform(0.975, 0.9995), 2)
            volume = rng.randint(2_000_000, 45_000_000)
            result.append({"time": trading_day.isoformat(), "open": open_price,
                           "high": high, "low": low, "close": close, "volume": volume})
            price = close
        return result

    @staticmethod
    def _intraday_series(symbol: str, daily_bar: dict[str, Any]) -> list[dict[str, Any]]:
        seed = int.from_bytes(hashlib.sha256(("intraday:" + symbol).encode("ascii")).digest()[:8], "big")
        rng = random.Random(seed)
        date_part = date.fromisoformat(daily_bar["time"])
        points = []
        previous = daily_bar["open"]
        interval_count = 48
        allocated_volume = 0
        for index in range(interval_count):
            ratio = (index + 1) / interval_count
            target = daily_bar["open"] + (daily_bar["close"] - daily_bar["open"]) * ratio
            close = daily_bar["close"] if index == interval_count - 1 else max(0.01, round(target + rng.uniform(-0.004, 0.004) * daily_bar["open"], 2))
            open_price = daily_bar["open"] if index == 0 else previous
            close = min(daily_bar["high"], max(daily_bar["low"], close))
            high = min(daily_bar["high"], round(max(open_price, close) * (1 + rng.uniform(0, 0.003)), 2))
            low = max(daily_bar["low"], round(min(open_price, close) * (1 - rng.uniform(0, 0.003)), 2))
            if index == 12:
                high = daily_bar["high"]
            if index == 36:
                low = daily_bar["low"]
            volume = daily_bar["volume"] - allocated_volume if index == interval_count - 1 else daily_bar["volume"] // interval_count
            allocated_volume += volume
            # Five-minute bars at session close times, excluding the lunch break.
            minute = (9 * 60 + 35 + index * 5) if index < 24 else (13 * 60 + 5 + (index - 24) * 5)
            stamp = datetime.combine(date_part, time(minute // 60, minute % 60), tzinfo=timezone(timedelta(hours=8)))
            points.append({"time": stamp.isoformat(), "open": open_price, "high": high,
                           "low": low, "close": close, "volume": volume})
            previous = close
        return points
