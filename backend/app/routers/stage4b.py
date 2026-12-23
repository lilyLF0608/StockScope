from datetime import datetime, time, timezone

from fastapi import APIRouter, Query

from app.market_models import DailyBar, SHANGHAI
from app.routers.market import _identity
from app.services.market_indicators import calculate_indicators
from app.services.market_requests import trading_dates
from app.services.stage4b_market_analysis import MarketAnalysisError, build_market_analysis, load_daily

router = APIRouter(prefix="/api/v1/market-analysis", tags=["stage4b-market-analysis"])

@router.get("/{query}")
def market_analysis(query: str, as_of: str | None = None, prediction_path: str | None = Query(None)):
    try:
        return build_market_analysis(query, as_of=as_of, prediction_path=prediction_path)
    except MarketAnalysisError as error:
        code, exchange = _identity(query)
        return {"stock_code": f"{code}.{'SH' if exchange == 'SSE' else 'SZ'}",
                "status": "unavailable", "reason": str(error)}


@router.get("/{query}/bars")
def market_analysis_bars(query: str, as_of: str | None = None):
    try:
        frame = load_daily(query, as_of=as_of)
    except (MarketAnalysisError, ValueError) as error:
        return {"symbol": query, "interval": "1d", "coverage": "empty", "source": "unavailable", "items": [], "reason": str(error)}
    code, exchange = _identity(query)
    fetched_at = datetime.now(timezone.utc)
    analysis = build_market_analysis(query, as_of=as_of)
    source = analysis["market_data"]["source"]
    adjustment = analysis["market_data"]["adjustment"]
    bars = []
    for row in frame.to_dict("records"):
        day = row["datetime"].date()
        bars.append(DailyBar(
            symbol=code, exchange=exchange, timestamp=datetime.combine(day, time(9, 30), SHANGHAI),
            end_at=datetime.combine(day, time(15), SHANGHAI), open=row["open"], high=row["high"],
            low=row["low"], close=row["close"], volume=int(row["volume"]), amount=0,
            source="kit_parquet" if "parquet" in source else "sina_daily", as_of=fetched_at,
            fetched_at=fetched_at, is_complete=True,
            raw_fields={"source": source, "input_file": "300750.SZ.parquet" if "parquet" in source else None},
            raw_volume_unit="share", raw_amount_unit="CNY", adjustment=adjustment,
        ))
    indicators = calculate_indicators(bars)
    closes = frame["close"]
    boll_mid = closes.rolling(20).mean()
    boll_std = closes.rolling(20).std(ddof=0)
    delta = closes.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi14 = (100 - 100 / (1 + gain / loss.replace(0, float("nan")))).fillna(100 if gain.iloc[-1] > 0 else 0)
    output = []
    for index, (bar, point) in enumerate(zip(bars, indicators)):
        output.append({"symbol": query.upper(), "exchange": exchange, "timestamp": bar.timestamp,
                       "end_at": bar.end_at, "as_of": bar.as_of, "fetched_at": bar.fetched_at,
                       "source": source, "open": float(bar.open), "high": float(bar.high),
                       "low": float(bar.low), "close": float(bar.close), "volume": bar.volume,
                       "amount": 0, "is_complete": True, "raw_volume_unit": "share",
                       "raw_amount_unit": "CNY", "indicators": {**{key: float(value) if value is not None else None
                           for key, value in point.items() if key != "timestamp"},
                           "rsi14": float(rsi14.iloc[index]) if index >= 14 else None,
                           "boll_mid": float(boll_mid.iloc[index]) if index >= 19 else None,
                           "boll_upper": float((boll_mid + 2 * boll_std).iloc[index]) if index >= 19 else None,
                           "boll_lower": float((boll_mid - 2 * boll_std).iloc[index]) if index >= 19 else None}})
    session_days = sorted(trading_dates())
    returned_days = {bar.timestamp.astimezone(SHANGHAI).date() for bar in bars}
    first_day = bars[0].timestamp.astimezone(SHANGHAI).date() if bars else None
    last_day = bars[-1].timestamp.astimezone(SHANGHAI).date() if bars else None
    missing = [day.isoformat() for day in session_days if first_day and last_day and first_day <= day <= last_day and day not in returned_days]
    return {"symbol": query.upper(), "exchange": exchange, "interval": "1d", "coverage": "partial" if missing else "available",
            "source": source, "adjustment": adjustment, "items": output,
            "last_updated": fetched_at.isoformat(), "latest_datetime": output[-1]["end_at"].isoformat() if output else None,
            "missing_sessions": missing}
