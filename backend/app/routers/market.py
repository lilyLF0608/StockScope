"""Versioned real-market API. The legacy /stocks routes remain Mock-backed."""

from datetime import date, datetime, timedelta, timezone
import re
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, AwareDatetime

from app.adapters.market_data_adapter import MarketSourceError, SinaHistoryAdapter, SinaIndexHistoryAdapter, WebQuoteAdapter
from app.market_models import DailyBar, MinuteBar, QuoteSnapshot, SHANGHAI
from app.market_intelligence import return_pct
from app.services.market_breadth import breadth_for_date as _breadth_for_date, verified_snapshot_breadth
from app.services.market_intelligence import MarketIntelligenceService
from app.services.market_indicators import calculate_daily_indicators, calculate_indicators
from app.services.market_service import MarketService
from app.services.market_store import MarketStore
from app.services.market_requests import (
    DAILY_CLOSE, DAILY_OPEN, MAX_QUOTE_AGE, MarketRequests, market_data_enabled, market_session, quote_status, trading_dates,
)
from app.services.intel_store import DEFAULT_DB_PATH
from app.adapters.security_master_adapter import AkShareSecurityMasterAdapter
from app.security_master import StockMaster


router = APIRouter(prefix="/api/v1/market", tags=["market"])
_store = MarketStore(DEFAULT_DB_PATH)
_history = SinaHistoryAdapter()
_index_history = SinaIndexHistoryAdapter()
_index_retry_after: dict[str, datetime] = {}
_INDEX_RETRY_COOLDOWN = timedelta(minutes=5)
_primary = WebQuoteAdapter("sina_quote")
_backup = WebQuoteAdapter("tencent_quote")
_requests = MarketRequests()
_intelligence = MarketIntelligenceService()
_security_master = AkShareSecurityMasterAdapter()
_security_loaded = False
_security_retry_after: datetime | None = None
_SECURITY_RETRY_COOLDOWN = timedelta(minutes=5)


class MarketBarResponse(BaseModel):
    symbol: str
    exchange: str
    timestamp: datetime
    end_at: datetime
    interval: Literal["1d", "5m"]
    open: float
    high: float
    low: float
    close: float
    volume: int
    amount: float
    source: str
    as_of: datetime | None
    fetched_at: datetime
    is_complete: bool
    raw_volume_unit: str
    raw_amount_unit: str
    indicators: dict[str, float | None] | None = None


class QuoteSnapshotResponse(BaseModel):
    symbol: str
    exchange: str
    name: str | None = None
    timestamp: datetime | None = None
    latest_price: float | None = None
    prev_close: float | None = None
    trade_date: date | None = None
    change: float | None = None
    return_pct: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    volume: int | None = None
    amount: float | None = None
    source: str | None = None
    as_of: datetime | None = None
    fetched_at: datetime | None = None
    is_complete: bool = False
    is_current: bool
    status: Literal["current", "recent", "stale", "unavailable"]
    price_status: Literal["live", "recent_close", "historical", "unavailable"] = "unavailable"
    session: str
    suspension: Literal["unknown"] = "unknown"
    raw_volume_unit: str | None = None
    raw_amount_unit: str | None = None


class MarketBarsResponse(BaseModel):
    symbol: str
    exchange: str
    interval: Literal["1d", "5m"]
    start: datetime
    end: datetime
    items: list[MarketBarResponse]
    coverage: Literal["available", "partial", "empty"]
    missing_sessions: list[date] = []
    source: str | None = None
    last_updated: datetime | None = None
    latest_datetime: datetime | None = None


class MarketStatusResponse(BaseModel):
    symbol: str
    exchange: str
    sources: list[str]
    latest_as_of: datetime | None
    latest_fetched_at: datetime | None
    status: Literal["current", "recent", "stale", "empty"]
    session: str
    suspension: Literal["unknown"] = "unknown"


class EnvironmentIndex(BaseModel):
    symbol: str
    name: str
    latest_close: float | None
    return_pct: float | None
    change: float | None = None
    historical_return_pct: float | None = None
    trade_date: date | None = None
    timestamp: datetime | None
    source: str | None
    status: Literal["available", "unavailable", "partial"]


class EnvironmentResponse(BaseModel):
    timestamp: datetime
    session: str
    indexes: list[EnvironmentIndex]
    sector_distribution: list[dict[str, str | float | None]]
    breadth: dict[str, object]
    events: list[dict]
    status: Literal["available", "partial", "unavailable"]


class MarketEventsResponse(BaseModel):
    symbol: str
    interval: Literal["1d", "5m"]
    events: list[dict]
    status: Literal["available", "partial", "unavailable"]
    limit_rule_status: Literal["unknown", "available"] = "unknown"


class SecurityListResponse(BaseModel):
    items: list[StockMaster]
    total_count: int
    valid_count: int
    coverage_status: Literal["complete", "partial", "unavailable"]
    source: str


class SecurityDetailResponse(BaseModel):
    item: StockMaster | None
    status: Literal["available", "unavailable"]


class SectorResponse(BaseModel):
    sector_code: str
    sector_name: str
    status: Literal["available", "unknown"]


def _ensure_security_master(store: MarketStore | None = None) -> None:
    global _security_loaded, _security_retry_after
    if _security_loaded:
        return
    target_store = store or _store
    snapshot = target_store.latest_universe_snapshot()
    if snapshot is not None and snapshot.coverage_status != "unavailable":
        _security_loaded = True
        return
    if not market_data_enabled():
        return
    now = datetime.now(timezone.utc)
    if _security_retry_after is not None and now < _security_retry_after:
        return
    try:
        items, snapshot = _security_master.fetch_current()
    except Exception:
        _security_retry_after = now + _SECURITY_RETRY_COOLDOWN
        return
    target_store.write_security_master(items, snapshot)
    _security_loaded = bool(items)
    _security_retry_after = None if items else now + _SECURITY_RETRY_COOLDOWN


def _identity(raw_symbol: str) -> tuple[str, Literal["SSE", "SZSE"]]:
    value = raw_symbol.strip().upper()
    suffixed = re.fullmatch(r"([0-9]{6})\.(SH|SZ)", value)
    if suffixed:
        value, prefix = suffixed.group(1), suffixed.group(2)
    else:
        match = re.fullmatch(r"(SH|SZ)?([0-9]{6})", value)
        if not match:
            raise ValueError("请输入六位沪深 A 股代码")
        prefix, value = match.groups()
    if value.startswith(("600", "601", "603", "605", "688", "689")) and prefix in (None, "SH"):
        exchange = "SSE"
    elif value.startswith(("000", "001", "002", "003", "300", "301")) and prefix in (None, "SZ"):
        exchange = "SZSE"
    else:
        raise ValueError("真实行情暂支持沪深 A 股，指数及其他标的暂不支持")
    return value, exchange


_ANALYSIS_WATCHLIST = [
    {"symbol": "600519", "exchange": "SSE", "name": "贵州茅台", "kind": "stock"},
    {"symbol": "300750", "exchange": "SZSE", "name": "宁德时代", "kind": "stock"},
    {"symbol": "601318", "exchange": "SSE", "name": "中国平安", "kind": "stock"},
    {"symbol": "000333", "exchange": "SZSE", "name": "美的集团", "kind": "stock"},
    {"symbol": "000001", "exchange": "SZSE", "name": "平安银行", "kind": "stock"},
]
_ANALYSIS_INDEXES = [
    {"symbol": "SH000001", "code": "000001.SH", "name": "上证指数", "kind": "index"},
    {"symbol": "SZ399001", "code": "399001.SZ", "name": "深证成指", "kind": "index"},
    {"symbol": "SH000300", "code": "000300.SH", "name": "沪深300", "kind": "index"},
    {"symbol": "SZ399006", "code": "399006.SZ", "name": "创业板指", "kind": "index"},
]


def get_market_store() -> MarketStore:
    return _store


def get_market_service(store: MarketStore = Depends(get_market_store)) -> MarketService:
    return MarketService(store)


def _bar_response(bar: DailyBar | MinuteBar, interval: Literal["1d", "5m"], indicator=None) -> MarketBarResponse:
    values = {key: float(getattr(bar, key)) for key in ("open", "high", "low", "close", "amount")}
    return MarketBarResponse(
        **{key: getattr(bar, key) for key in ("symbol", "exchange", "timestamp", "end_at", "volume", "source", "as_of", "fetched_at", "is_complete", "raw_volume_unit", "raw_amount_unit")},
        **values, interval=interval, indicators=indicator,
    )


@router.get("/{symbol}/quote", response_model=QuoteSnapshotResponse)
def get_market_quote(symbol: str, service: MarketService = Depends(get_market_service)) -> QuoteSnapshotResponse:
    code, exchange = _identity(symbol)
    return _market_price(code, exchange, service, datetime.now(timezone.utc), refresh=True)


@router.get("/watchlist/quotes", response_model=list[QuoteSnapshotResponse])
def get_watchlist_quotes(
    symbols: list[str] = Query(min_length=1, max_length=30),
    service: MarketService = Depends(get_market_service),
) -> list[QuoteSnapshotResponse]:
    identities = dict.fromkeys(_identity(symbol) for symbol in symbols)
    now = datetime.now(timezone.utc)
    return [_market_price(code, exchange, service, now) for code, exchange in identities]


def _market_price(code, exchange, service: MarketService, now: datetime, *, refresh: bool = False):
    session = market_session(now)
    closes = service.store.latest_daily_closes(code, exchange, now)
    if session != "trading" and closes:
        return _closing_price(closes, session, now)

    if refresh:
        quote, session, status = _requests.quote(service.store, service, _primary, _backup, code, exchange, now)
        now = datetime.now(timezone.utc)
    else:
        quote = service.store.latest_quote(code, exchange)
        status = quote_status(quote, session, now)

    if quote is not None and (
        quote.as_of > now or quote.fetched_at > now
        or (status == "current" and quote.as_of.astimezone(SHANGHAI).date() != now.astimezone(SHANGHAI).date())
    ):
        quote = None
        status = "unavailable"
    if status != "current" and closes and (quote is None or quote.as_of <= closes[0].end_at):
        return _closing_price(closes, session, now)
    if quote is None:
        return QuoteSnapshotResponse(
            symbol=code, exchange=exchange, is_current=False, status=status, session=session,
        )
    return QuoteSnapshotResponse(
        symbol=quote.symbol, exchange=quote.exchange, timestamp=quote.timestamp,
        name=quote.raw_fields.get("0" if quote.source == "sina_quote" else "1"),
        trade_date=quote.as_of.astimezone(SHANGHAI).date(),
        latest_price=float(quote.latest_price), prev_close=float(quote.prev_close), open=float(quote.open),
        change=float(quote.latest_price - quote.prev_close),
        return_pct=float(return_pct(quote.latest_price, quote.prev_close)),
        high=float(quote.high), low=float(quote.low), volume=quote.volume, amount=float(quote.amount),
        source=quote.source, as_of=quote.as_of, fetched_at=quote.fetched_at, is_complete=quote.is_complete,
        is_current=status == "current", status=status, session=session,
        price_status="live" if status == "current" else "historical",
        raw_volume_unit=quote.raw_volume_unit, raw_amount_unit=quote.raw_amount_unit,
    )


@router.get("/{symbol}/bars", response_model=MarketBarsResponse)
def get_market_bars(
    symbol: str, interval: Literal["1d", "5m"] = Query("1d"),
    start: AwareDatetime = Query(...), end: AwareDatetime = Query(...),
    service: MarketService = Depends(get_market_service),
) -> MarketBarsResponse:
    code, exchange = _identity(symbol)
    if start.utcoffset() is None or end.utcoffset() is None or not timedelta(0) < end - start <= timedelta(days=3660):
        raise ValueError("行情区间须包含时区，且长度在 0 至 3660 天之间")
    now = datetime.now(timezone.utc)
    items, coverage = _requests.bars(service.store, _history, code, exchange, interval, start, end, now)
    if interval == "1d":
        indicators = calculate_daily_indicators(items, trading_dates(), now)
        items = _with_intraday_daily_bar(items, service.store, code, exchange, start, end, now)
    else:
        indicators = calculate_indicators(items)
    indicator_map = {point["timestamp"]: point for point in indicators}
    missing_indicators = {key: None for key in (
        "ma5", "ma10", "ma20", "ma60", "dif", "dea", "macd", "rsi6", "rsi12", "rsi24",
    )}
    output = []
    for item in items:
        if item.timestamp < start:
            continue
        point = indicator_map.get(item.timestamp.isoformat(), missing_indicators)
        output.append(_bar_response(item, interval, {
            key: float(value) if value is not None else None
            for key, value in point.items() if key != "timestamp"
        }))
    missing_sessions = []
    if interval == "1d":
        returned_days = {item.timestamp.astimezone(SHANGHAI).date() for item in items if item.is_complete and item.end_at <= now}
        local_start, local_end = start.astimezone(SHANGHAI).date(), min(end, now).astimezone(SHANGHAI).date()
        missing_sessions = [day for day in trading_dates() if local_start <= day <= local_end
                            and datetime.combine(day, DAILY_CLOSE, SHANGHAI) <= now and day not in returned_days]
    return MarketBarsResponse(symbol=code, exchange=exchange, interval=interval, start=start, end=end,
                              items=output, coverage=coverage, missing_sessions=missing_sessions)


@router.get("/watchlist")
def get_analysis_watchlist():
    return {"items": [*_ANALYSIS_WATCHLIST, *_ANALYSIS_INDEXES], "source": "StockScope configured watchlist", "status": "available"}


@router.get("/indexes/{symbol}/bars", response_model=MarketBarsResponse)
def get_index_bars(symbol: str, interval: Literal["1d"] = Query("1d"),
                   start: AwareDatetime = Query(...), end: AwareDatetime = Query(...),
                   store: MarketStore = Depends(get_market_store)) -> MarketBarsResponse:
    aliases = {item["symbol"]: item for item in _ANALYSIS_INDEXES}
    aliases.update({item["code"]: item for item in _ANALYSIS_INDEXES})
    index = aliases.get(symbol.strip().upper())
    if index is None:
        raise ValueError("unsupported mainland index")
    if start.utcoffset() is None or end.utcoffset() is None or not timedelta(0) < end - start <= timedelta(days=3660):
        raise ValueError("行情区间须包含时区，且长度在 0 至 3660 天之间")
    now = datetime.now(timezone.utc)
    code, exchange = SinaIndexHistoryAdapter.INDEXES[index["symbol"]]
    limit = min(end, now)
    rows = store.daily(code, exchange, "sina_index_daily", start, limit) if limit > start else []
    if not rows or rows[-1].end_at < limit - timedelta(days=7):
        try:
            fetched = _requests.upstream(
                "sina_history",
                lambda: _index_history.daily(index["symbol"], start.astimezone(SHANGHAI).date(), limit.astimezone(SHANGHAI).date()),
            )
            store.write(row for row in fetched if row.end_at <= now)
            rows = store.daily(code, exchange, "sina_index_daily", start, limit)
        except (MarketSourceError, OSError, ValueError, RuntimeError):
            pass
    rows = [row for row in rows if row.is_complete and row.end_at <= now]
    output = [_bar_response(row, "1d").model_copy(update={"symbol": index["symbol"]}) for row in rows]
    known_sessions = trading_dates()
    expected = [day for day in known_sessions if start.astimezone(SHANGHAI).date() <= day <= limit.astimezone(SHANGHAI).date()
                and datetime.combine(day, DAILY_CLOSE, SHANGHAI) <= now]
    returned = {row.end_at.astimezone(SHANGHAI).date() for row in rows}
    coverage = "empty" if not rows else "partial" if not expected or any(day not in returned for day in expected) else "available"
    return MarketBarsResponse(symbol=index["symbol"], exchange=exchange, interval="1d", start=start, end=end,
                              items=output, coverage=coverage, missing_sessions=[day for day in expected if day not in returned],
                              source="sina_index_daily" if rows else None,
                              last_updated=max((row.fetched_at for row in rows), default=None),
                              latest_datetime=max((row.end_at for row in rows), default=None))


def _with_intraday_daily_bar(items, store: MarketStore, code, exchange, start, end, now):
    local = now.astimezone(SHANGHAI)
    opened = datetime.combine(local.date(), DAILY_OPEN, SHANGHAI)
    closed = datetime.combine(local.date(), DAILY_CLOSE, SHANGHAI)
    if not (start <= opened < end and opened <= now < closed and market_session(now) == "trading"):
        return items
    if any(bar.timestamp == opened and bar.is_complete for bar in items):
        return items
    quote = store.latest_quote(code, exchange)
    if (quote is None or quote.source not in ("sina_quote", "tencent_quote")
            or not opened <= quote.as_of <= min(end, now)
            or quote.fetched_at > now or now - quote.as_of > MAX_QUOTE_AGE):
        return items
    data = quote.model_dump(exclude={"prev_close", "timestamp", "is_complete"})
    bar = DailyBar(**data, timestamp=opened, end_at=closed, is_complete=False)
    return [*(item for item in items if item.timestamp != opened), bar]


@router.get("/{symbol}/status", response_model=MarketStatusResponse)
def get_market_status(symbol: str, store: MarketStore = Depends(get_market_store)) -> MarketStatusResponse:
    code, exchange = _identity(symbol)
    quote = store.latest_quote(code, exchange)
    now = datetime.now(timezone.utc)
    session = market_session(now)
    status = "empty" if quote is None else quote_status(quote, session, now)
    return MarketStatusResponse(
        symbol=code, exchange=exchange,
        sources=[] if quote is None else [quote.source],
        latest_as_of=None if quote is None else quote.as_of,
        latest_fetched_at=None if quote is None else quote.fetched_at,
        status=status, session=session,
    )


def _closing_price(closes: list[DailyBar], session: str, now: datetime) -> QuoteSnapshotResponse:
    latest, *older = closes
    day = latest.end_at.astimezone(SHANGHAI).date()
    sessions = _completed_sessions(now)
    dates = trading_dates()
    previous = None
    if older and day in dates:
        previous_session = max((session_day for session_day in dates if session_day < day), default=None)
        if older[0].end_at.astimezone(SHANGHAI).date() == previous_session:
            previous = older[0].close
    recent = bool(sessions and day == sessions[-1])
    return QuoteSnapshotResponse(
        symbol=latest.symbol, exchange=latest.exchange, timestamp=latest.timestamp,
        trade_date=day, latest_price=float(latest.close),
        prev_close=float(previous) if previous is not None else None,
        change=float(latest.close - previous) if previous is not None else None,
        return_pct=float(return_pct(latest.close, previous)) if previous is not None else None,
        open=float(latest.open), high=float(latest.high), low=float(latest.low),
        volume=latest.volume, amount=float(latest.amount), source=latest.source,
        as_of=latest.end_at, fetched_at=latest.fetched_at, is_complete=True, is_current=False,
        status="recent" if recent else "stale", session=session,
        price_status="recent_close" if recent else "historical",
        raw_volume_unit=latest.raw_volume_unit, raw_amount_unit=latest.raw_amount_unit,
    )


def _completed_sessions(now: datetime) -> tuple[date, ...]:
    local = now.astimezone(SHANGHAI)
    dates = trading_dates()
    if not dates or not min(dates) <= local.date() <= max(dates):
        return ()
    return tuple(sorted(day for day in dates if day < local.date() or
                        (day == local.date() and local.time() >= DAILY_CLOSE)))


def _completed_daily_rows(rows, now, code, exchange, source):
    return {
        row.timestamp.astimezone(SHANGHAI).date(): row
        for row in rows
        if (row.symbol, row.exchange, row.source, row.adjustment) == (code, exchange, source, "none")
        and row.is_complete and row.end_at <= now and row.close.is_finite() and row.close > 0
    }


def _environment_index(symbol, name, bars, sessions):
    if not bars:
        return EnvironmentIndex(symbol=symbol, name=name, latest_close=None, return_pct=None,
                                timestamp=None, source=None, status="unavailable")
    day = max(bars)
    latest = bars[day]
    # The current comparison uses the same calendar pair for all four indexes.
    valid = (len(sessions) >= 2 and day == sessions[-1] and sessions[-2] in bars
             and all(session in bars for session in sessions if session >= min(bars)))
    previous = bars[sessions[-2]] if valid else None
    historical_day = max((session for session in sessions if session < day), default=None)
    historical_previous = bars.get(historical_day) if day in sessions and not valid else None
    return EnvironmentIndex(
        symbol=symbol, name=name, latest_close=float(latest.close), timestamp=latest.timestamp,
        source=latest.source, trade_date=day, status="available" if valid else "partial",
        return_pct=float(return_pct(latest.close, previous.close)) if previous else None,
        change=float(latest.close - previous.close) if previous else None,
        historical_return_pct=float(return_pct(latest.close, historical_previous.close)) if historical_previous else None,
    )


@router.get("/environment", response_model=EnvironmentResponse)
def get_market_environment(store: MarketStore = Depends(get_market_store)) -> EnvironmentResponse:
    """Return index comparison and explicitly scoped breadth/sector coverage."""
    return build_market_environment(store, datetime.now(timezone.utc), current=True)


def build_market_environment(store: MarketStore, now: datetime, *, current: bool = False) -> EnvironmentResponse:
    sessions = _completed_sessions(now)
    index_defs = [("SH000001", "上证指数"), ("SZ399001", "深证成指"),
                  ("SH000300", "沪深300"), ("SZ399006", "创业板指")]
    items: list[EnvironmentIndex] = []
    for symbol, name in index_defs:
        code = symbol[2:]
        exchange = "SSE" if symbol.startswith("SH") else "SZSE"
        rows = store.daily(code, exchange, "sina_index_daily", now - timedelta(days=120), now)
        bars = _completed_daily_rows(rows, now, code, exchange, "sina_index_daily")
        item = _environment_index(symbol, name, bars, sessions)
        if (current and item.status != "available" and market_data_enabled() and sessions
                and now >= _index_retry_after.get(symbol, now)):
            _index_retry_after[symbol] = now + _INDEX_RETRY_COOLDOWN
            try:
                fetched = _index_history.daily(symbol, now.astimezone(SHANGHAI).date() - timedelta(days=180), sessions[-1])
                store.write(_completed_daily_rows(fetched, now, code, exchange, "sina_index_daily").values())
                rows = store.daily(code, exchange, "sina_index_daily", now - timedelta(days=120), now)
                item = _environment_index(
                    symbol, name, _completed_daily_rows(rows, now, code, exchange, "sina_index_daily"), sessions,
                )
                if item.status == "available":
                    _index_retry_after.pop(symbol, None)
            except (MarketSourceError, OSError, ValueError, RuntimeError):
                pass
        items.append(item)
    breadth = verified_snapshot_breadth(now.astimezone(SHANGHAI).date()) if current else None
    breadth = breadth or {"status": "unavailable", "reason": "verified_snapshot_unavailable"}
    available = sum(item.status == "available" for item in items)
    status = "available" if available == len(items) else (
        "partial" if any(item.latest_close is not None for item in items) else "unavailable"
    )
    return EnvironmentResponse(timestamp=now, session=market_session(now), indexes=items,
        sector_distribution=[], breadth=breadth, events=[], status=status)


@router.get("/{symbol}/events", response_model=MarketEventsResponse)
def get_market_events(symbol: str, interval: Literal["1d", "5m"] = Query("1d"),
                      store: MarketStore = Depends(get_market_store)) -> MarketEventsResponse:
    code, exchange = _identity(symbol)
    if interval == "5m":
        return MarketEventsResponse(symbol=code, interval=interval, events=[], status="unavailable")
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=180)
    rows = store.daily(code, exchange, "sina_daily", start, now)
    if not rows:
        return MarketEventsResponse(symbol=code, interval=interval, events=[], status="unavailable")
    bars = _completed_daily_rows(rows, now, code, exchange, "sina_daily")
    sessions = _completed_sessions(now)
    expected = tuple(day for day in sessions if datetime.combine(day, DAILY_OPEN, SHANGHAI) >= start)
    local = now.astimezone(SHANGHAI)
    pending = DAILY_OPEN <= local.time() < DAILY_CLOSE and local.date() in trading_dates()
    dates = trading_dates()
    if (not dates or start.astimezone(SHANGHAI).date() < min(dates)
            or len(expected) < 21 or pending or tuple(sorted(bars)) != expected
            or len(bars) != len(rows) or any(row.volume <= 0 for row in bars.values())):
        return MarketEventsResponse(symbol=code, interval=interval, events=[], status="partial")
    rows = [bars[day] for day in expected]
    events = []
    for index in range(20, len(rows)):
        event = _intelligence.volume_event(
            rows[index], [row.volume for row in rows[index - 20:index]], rows[index - 1].close, interval=interval,
        )
        if event is not None:
            events.append(event.model_dump(mode="json"))
    return MarketEventsResponse(symbol=code, interval=interval, events=events,
        status="available")


@router.get("/securities", response_model=SecurityListResponse)
def list_securities() -> SecurityListResponse:
    _ensure_security_master(_store)
    items = _store.list_security_master()
    snapshot = _store.latest_universe_snapshot()
    valid_count = sum(item.status == "available" for item in items)
    return SecurityListResponse(
        items=items,
        total_count=snapshot.total_count if snapshot else len(items),
        valid_count=valid_count,
        coverage_status=snapshot.coverage_status if snapshot else "partial" if items else "unavailable",
        source=snapshot.source if snapshot else items[0].source if items else "unavailable",
    )


@router.get("/securities/{symbol}", response_model=SecurityDetailResponse)
def get_security(symbol: str) -> SecurityDetailResponse:
    _ensure_security_master(_store)
    value = re.sub(r"^(SH|SZ|BJ)", "", symbol.strip().upper())
    items = _store.list_security_master(value)
    return SecurityDetailResponse(item=items[0] if items else None, status="available" if items else "unavailable")


@router.get("/securities/{symbol}/sector", response_model=SectorResponse)
def get_security_sector(symbol: str, trade_date: date = Query(...)) -> SectorResponse:
    # Historical industry mappings are not available from the verified current-list sources.
    return SectorResponse(sector_code="", sector_name="", status="unknown")


@router.get("/sectors", response_model=list[SectorResponse])
def list_sectors() -> list[SectorResponse]:
    return []


@router.get("/breadth", response_model=dict)
def get_market_breadth(trade_date: date | None = None, store: MarketStore = Depends(get_market_store)) -> dict:
    selected = trade_date or datetime.now(timezone.utc).astimezone(SHANGHAI).date()
    snapshot = verified_snapshot_breadth(selected)
    if snapshot is not None:
        return snapshot
    return {"status": "unavailable", "trade_date": selected.isoformat(),
            "reason": "verified_snapshot_unavailable", "source": "stage4f4_verified_snapshot"}
