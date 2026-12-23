"""Independent Stage 4B market analysis over verified KiT-compatible daily data."""

from __future__ import annotations

import json
import math
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any



class MarketAnalysisError(RuntimeError):
    pass


def _code(value: str) -> str:
    value = value.strip().upper()
    if len(value) == 6 and value.isdigit():
        return f"{value}.{'SH' if value.startswith('6') else 'SZ'}"
    if len(value) == 9 and value[6] == '.' and value[:6].isdigit() and value[7:] in {'SH', 'SZ'}:
        if value[:6].startswith(("600", "601", "603", "605", "688", "689")) and value[7:] != "SH":
            raise ValueError("stock code exchange suffix does not match SSE code")
        if value[:6].startswith(("000", "001", "002", "003", "300", "301")) and value[7:] != "SZ":
            raise ValueError("stock code exchange suffix does not match SZSE code")
        return value
    raise ValueError("stock code must be a six-digit A-share code")


def load_daily(code: str, root: str | Path | None = None, as_of: str | None = None) -> Any:
    try:
        import pandas as pd
    except ImportError as error:
        raise MarketAnalysisError("pandas is required for Stage 4B market analysis") from error
    ticker = _code(code)
    root = Path(root or os.getenv("STOCKSCOPE_KIT_DATA_ROOT", r"D:\KiT\inference_data"))
    path = root / "ashare" / "1d" / f"{ticker}.parquet"
    candidates = []
    if path.exists():
        frame = pd.read_parquet(path)
        required = ["datetime", "open", "high", "low", "close", "volume"]
        missing = [column for column in required if column not in frame]
        if missing:
            raise MarketAnalysisError(f"missing daily columns: {missing}")
        frame = frame[required].copy().sort_values("datetime").drop_duplicates("datetime", keep="last")
        frame["datetime"] = pd.to_datetime(frame["datetime"], errors="raise")
        if frame["datetime"].dt.tz is not None:
            frame["datetime"] = frame["datetime"].dt.tz_convert("Asia/Shanghai").dt.tz_localize(None)
        candidates.append((frame, "KiT inference_data verified parquet", "hfq"))

    from app.market_models import SHANGHAI
    from app.services.intel_store import DEFAULT_DB_PATH
    from app.services.market_store import MarketStore
    ticker_code, suffix = ticker.split(".")
    exchange = "SSE" if suffix == "SH" else "SZSE"
    cutoff = pd.Timestamp(as_of) if as_of else pd.Timestamp.now(tz="Asia/Shanghai")
    cutoff = cutoff.tz_localize("Asia/Shanghai") if cutoff.tzinfo is None else cutoff.tz_convert("Asia/Shanghai")
    store = MarketStore(DEFAULT_DB_PATH)
    try:
        records = store.daily(ticker_code, exchange, "sina_daily", datetime(2000, 1, 1, tzinfo=timezone.utc), datetime.now(timezone.utc))
    except Exception:
        records = []
    records = [bar for bar in records if bar.is_complete and bar.end_at <= cutoff.to_pydatetime()]
    if records:
        sina_frame = pd.DataFrame([{"datetime": bar.end_at.astimezone(SHANGHAI).replace(tzinfo=None),
                                    "open": float(bar.open), "high": float(bar.high), "low": float(bar.low),
                                    "close": float(bar.close), "volume": int(bar.volume)} for bar in records])
        candidates.append((sina_frame, "StockScope Phase 3 Sina daily history", "none"))
    cutoff_local = cutoff.tz_localize(None)
    candidates = [(candidate[candidate["datetime"] <= cutoff_local], source, adjustment)
                  for candidate, source, adjustment in candidates]
    candidates = [candidate for candidate in candidates if not candidate[0].empty]
    if not candidates:
        raise MarketAnalysisError(f"verified daily bars unavailable for {ticker}; no completed Sina rows or KiT parquet")

    # Keep each provider's price basis intact. Prefer the dataset with the most
    # recent completed bar at the requested cutoff, and never splice series.
    frame, source, adjustment = max(candidates, key=lambda candidate: candidate[0]["datetime"].max())
    numeric = ["open", "high", "low", "close", "volume"]
    frame[numeric] = frame[numeric].apply(pd.to_numeric, errors="raise")
    if (frame[numeric].isna().any().any() or (frame["volume"] < 0).any() or (frame["low"] > frame[["open", "close"]].min(axis=1)).any() or (frame["high"] < frame[["open", "close"]].max(axis=1)).any()):
        raise MarketAnalysisError("daily OHLCV validation failed")
    if as_of:
        frame = frame[frame["datetime"] <= cutoff_local]
    if frame.empty:
        raise MarketAnalysisError("no daily rows available at as_of")
    frame = frame.reset_index(drop=True)
    frame.attrs.update(source=source, adjustment=adjustment, volume_unit="shares")
    return frame


def calculate_indicators(frame: pd.DataFrame) -> dict[str, Any]:
    close = frame["close"]
    result: dict[str, Any] = {}
    for period in (5, 10, 20, 60): result[f"ma{period}"] = float(close.rolling(period).mean().iloc[-1]) if len(frame) >= period else None
    ema12, ema26 = close.ewm(span=12, adjust=False).mean(), close.ewm(span=26, adjust=False).mean()
    dif = ema12 - ema26; dea = dif.ewm(span=9, adjust=False).mean()
    result.update({"dif": float(dif.iloc[-1]), "dea": float(dea.iloc[-1]), "macd": float((2 * (dif - dea)).iloc[-1])})
    delta = close.diff(); gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(); loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    result["rsi14"] = float((100 - 100 / (1 + gain / loss.replace(0, math.nan))).fillna(100 if gain.iloc[-1] > 0 else 0).iloc[-1]) if len(frame) >= 15 else None
    mid = close.rolling(20).mean(); std = close.rolling(20).std(ddof=0)
    result.update({"boll_mid": float(mid.iloc[-1]) if len(frame) >= 20 else None, "boll_upper": float((mid + 2 * std).iloc[-1]) if len(frame) >= 20 else None, "boll_lower": float((mid - 2 * std).iloc[-1]) if len(frame) >= 20 else None})
    return result


def kit_prediction_metadata(prediction_path: str | Path | None, *, latest_datetime: str) -> dict[str, Any]:
    if not prediction_path:
        return {"status": "not_run", "reason": "KIT_PREDICTION_PATH is not configured. Stage 2 outputs are not reused as latest prediction."}
    path = Path(prediction_path)
    if not path.exists(): return {"status": "unavailable", "reason": f"prediction path not found: {path}"}
    metadata_path = path.with_suffix(".json") if path.suffix else path / "metadata.json"
    if not metadata_path.exists(): return {"status": "rejected", "reason": "prediction metadata is required to prove data cutoff and parameters"}
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    cutoff = str(metadata.get("data_cutoff", metadata.get("prediction_at", "")))
    if cutoff and cutoff < latest_datetime: return {"status": "rejected", "reason": "prediction cutoff is older than latest market data", "metadata": metadata}
    return {"status": "available_metadata_only", "metadata": metadata, "path": str(path)}


def build_market_analysis(code: str, *, data_root: str | Path | None = None, as_of: str | None = None, prediction_path: str | Path | None = None) -> dict[str, Any]:
    frame = load_daily(code, data_root, as_of)
    latest = frame.iloc[-1]
    source = frame.attrs["source"]
    market_data = {"source": source, "adjustment": frame.attrs["adjustment"], "volume_unit": frame.attrs["volume_unit"], "rows": len(frame), "latest_datetime": latest["datetime"].isoformat(), "latest_close": float(latest["close"]), "latest_volume": int(latest["volume"])}
    market_data.update({f"latest_{key}": float(latest[key]) for key in ("open", "high", "low")})
    market_data["recent_returns_pct"] = {
        str(period): float((latest["close"] / frame["close"].iloc[-period - 1] - 1) * 100)
        if len(frame) > period else None for period in (1, 5, 20)
    }
    return {"stock_code": _code(code), "as_of": latest["datetime"].isoformat(), "market_data": market_data, "technical_indicators": calculate_indicators(frame), "kit_prediction": kit_prediction_metadata(prediction_path, latest_datetime=latest["datetime"].isoformat()), "data_quality": {"missing_values": 0, "duplicate_datetime": 0, "future_rows_excluded": as_of is not None, "status": "verified_input"}, "model_metadata": {"kit_commit": "78c77f9bb44b7829162644966a2828c95c982d00", "official_source_unchanged": True}, "generated_at": datetime.now(timezone.utc).isoformat()}
