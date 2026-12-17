"""Provider inputs and normalization for the verified Sina and Tencent feeds."""

from collections.abc import Callable, Mapping
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Literal, Protocol
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from app.market_models import DailyBar, Exchange, MinuteBar, QuoteSnapshot, SHANGHAI


class MarketSourceError(RuntimeError):
    """A provider could not supply a usable market record."""


class HistoryProvider(Protocol):
    def daily(self, symbol: str, exchange: Exchange, start: date, end: date) -> list[DailyBar]: ...

    def minutes(self, symbol: str, exchange: Exchange) -> list[MinuteBar]: ...


class QuoteProvider(Protocol):
    def quote(self, symbol: str, exchange: Exchange) -> QuoteSnapshot: ...


def provider_symbol(symbol: str, exchange: Exchange) -> str:
    if not re.fullmatch(r"[0-9]{6}", symbol) or exchange not in ("SSE", "SZSE"):
        raise ValueError("this provider supports six-digit SSE and SZSE stock symbols")
    return ("sh" if exchange == "SSE" else "sz") + symbol


def _history_fields(
    row: Mapping[str, object], symbol: str, exchange: Exchange, fetched_at: datetime, source: str
) -> dict:
    return {
        **{key: str(row[key]) for key in ("open", "high", "low", "close", "volume", "amount")},
        "symbol": symbol,
        "exchange": exchange,
        "source": source,
        "as_of": None,
        "fetched_at": fetched_at,
        "raw_fields": {key: None if value is None else str(value) for key, value in row.items()},
        "raw_volume_unit": "share",
        "raw_amount_unit": "CNY",
    }


def parse_sina_daily(row: Mapping[str, object], symbol: str, exchange: Exchange, fetched_at: datetime) -> DailyBar:
    trading_date = date.fromisoformat(str(row["date"]))
    start = datetime.combine(trading_date, time(9, 30), SHANGHAI)
    end = datetime.combine(trading_date, time(15), SHANGHAI)
    return DailyBar(
        **_history_fields(row, symbol, exchange, fetched_at, "sina_daily"),
        timestamp=start, end_at=end, is_complete=end <= fetched_at,
    )


def parse_sina_minute(row: Mapping[str, object], symbol: str, exchange: Exchange, fetched_at: datetime) -> MinuteBar:
    end = datetime.strptime(str(row["day"]), "%Y-%m-%d %H:%M:%S").replace(tzinfo=SHANGHAI)
    return MinuteBar(
        **_history_fields(row, symbol, exchange, fetched_at, "sina_minute"),
        timestamp=end - timedelta(minutes=5), end_at=end, interval_minutes=5,
        is_complete=end <= fetched_at,
    )


class SinaHistoryAdapter:
    """Uses the separately installed AkShare history SDK when explicitly called."""

    def daily(self, symbol: str, exchange: Exchange, start: date, end: date) -> list[DailyBar]:
        if end < start:
            raise ValueError("invalid daily date range")
        code = provider_symbol(symbol, exchange)
        try:
            from akshare import stock_zh_a_hist_sina
        except ImportError as exc:
            raise MarketSourceError("AkShare is not installed") from exc

        frame = stock_zh_a_hist_sina(
            symbol=code, period="daily", start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"), adjust="",
        )
        fetched_at = datetime.now(timezone.utc)
        return [parse_sina_daily(row, symbol, exchange, fetched_at) for row in frame.to_dict("records")]

    def minutes(self, symbol: str, exchange: Exchange) -> list[MinuteBar]:
        code = provider_symbol(symbol, exchange)
        try:
            from akshare import stock_zh_a_hist_min_sina
        except ImportError as exc:
            raise MarketSourceError("AkShare is not installed") from exc

        frame = stock_zh_a_hist_min_sina(symbol=code, period="5", adjust="")
        fetched_at = datetime.now(timezone.utc)
        return [parse_sina_minute(row, symbol, exchange, fetched_at) for row in frame.to_dict("records")]


class SinaIndexHistoryAdapter:
    """Finite, symbol-scoped index history adapter. It never calls a market-wide endpoint."""

    INDEXES = {
        "SH000001": ("000001", "SSE"),
        "SZ399001": ("399001", "SZSE"),
        "SH000300": ("000300", "SSE"),
        "SZ399006": ("399006", "SZSE"),
    }

    def daily(self, symbol: str, start: date, end: date) -> list[DailyBar]:
        normalized = symbol.upper()
        if normalized not in self.INDEXES:
            raise ValueError("unsupported index symbol")
        code, exchange = self.INDEXES[normalized]
        provider_code = ("sh" if exchange == "SSE" else "sz") + code
        try:
            from akshare import stock_zh_a_hist_sina
        except ImportError as exc:
            raise MarketSourceError("AkShare is not installed") from exc
        frame = stock_zh_a_hist_sina(symbol=provider_code, period="daily",
                                     start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"), adjust="")
        fetched_at = datetime.now(timezone.utc)
        return [parse_sina_daily(row, code, exchange, fetched_at).model_copy(update={"source": "sina_index_daily"})
                for row in frame.to_dict("records")]


QuoteSource = Literal["sina_quote", "tencent_quote"]
QuoteTransport = Callable[[Request, float], bytes]


def _split_quote(body: str, variable: str, separator: str) -> list[str]:
    match = re.fullmatch(r'(?:var )?' + re.escape(variable) + r'="([^"\r\n]+)";', body.strip())
    if not match:
        raise ValueError("empty quote or unexpected response symbol")
    return match[1].split(separator)


def parse_quote(
    source: QuoteSource, body: str, symbol: str, exchange: Exchange, fetched_at: datetime
) -> QuoteSnapshot:
    code = provider_symbol(symbol, exchange)
    try:
        if source == "sina_quote":
            fields = _split_quote(body, "hq_str_" + code, ",")
            prices = [fields[index] for index in (1, 4, 5, 3, 2)]
            volume, amount = int(fields[8]), Decimal(fields[9])
            volume_unit = "share"
            raw_time = datetime.strptime(f"{fields[30]} {fields[31]}", "%Y-%m-%d %H:%M:%S")
        elif source == "tencent_quote":
            fields = _split_quote(body, "v_" + code, "~")
            prices = [fields[index] for index in (5, 33, 34, 3, 4)]
            lots = int(fields[36])
            if fields[2] != symbol or lots != int(fields[6]):
                raise ValueError("inconsistent Tencent symbol or volume")
            volume, amount = lots * 100, Decimal(fields[35].split("/")[2])
            volume_unit = "lot"
            raw_time = datetime.strptime(fields[30], "%Y%m%d%H%M%S")
        else:
            raise ValueError("unsupported quote source")
        as_of = raw_time.replace(tzinfo=SHANGHAI)
        opening, high, low, latest, previous = prices
        return QuoteSnapshot(
            symbol=symbol, exchange=exchange, timestamp=as_of, as_of=as_of, fetched_at=fetched_at,
            open=opening, high=high, low=low, close=latest, prev_close=previous,
            volume=volume, amount=amount, source=source, is_complete=True,
            raw_fields={"body": body, **{str(index): value for index, value in enumerate(fields)}},
            raw_volume_unit=volume_unit, raw_amount_unit="CNY",
        )
    except (IndexError, ValueError, InvalidOperation) as exc:
        raise MarketSourceError(f"{source} returned an unusable quote for {code}") from exc


class NoQuoteRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_quote(request: Request, timeout: float) -> bytes:
    opener = build_opener(ProxyHandler({}), NoQuoteRedirects())
    with opener.open(request, timeout=timeout) as response:
        if response.status != 200:
            raise MarketSourceError(f"unexpected quote HTTP status {response.status}")
        return response.read()


class WebQuoteAdapter:
    def __init__(self, source: QuoteSource, transport: QuoteTransport = _http_quote) -> None:
        if source not in ("sina_quote", "tencent_quote"):
            raise ValueError("unsupported quote source")
        self.source = source
        self.transport = transport

    def quote(self, symbol: str, exchange: Exchange) -> QuoteSnapshot:
        code = provider_symbol(symbol, exchange)
        if self.source == "sina_quote":
            request = Request("https://hq.sinajs.cn/list=" + code, headers={"Referer": "https://finance.sina.com.cn/"})
        else:
            request = Request("https://qt.gtimg.cn/q=" + code)
        try:
            body = self.transport(request, 8.0).decode("gb18030")
        except (OSError, UnicodeError) as exc:
            raise MarketSourceError(f"{self.source} could not retrieve {code}") from exc
        return parse_quote(self.source, body, symbol, exchange, datetime.now(timezone.utc))
