"""Explicit ingestion and fresh-quote selection for the market store."""

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

from app.adapters.market_data_adapter import HistoryProvider, MarketSourceError, QuoteProvider
from app.market_models import Exchange, QuoteSnapshot, SHANGHAI
from app.services.market_store import MarketStore


class MarketService:
    def __init__(self, store: MarketStore) -> None:
        self.store = store

    def refresh_daily(
        self, provider: HistoryProvider, symbol: str, exchange: Exchange, start: date, end: date,
    ) -> int:
        return self.store.write(provider.daily(symbol, exchange, start, end))

    def refresh_minutes(self, provider: HistoryProvider, symbol: str, exchange: Exchange) -> int:
        return self.store.write(provider.minutes(symbol, exchange))

    def fresh_quote(
        self, symbol: str, exchange: Exchange, primary: QuoteProvider, backup: QuoteProvider,
        *, max_age: timedelta, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> QuoteSnapshot | None:
        """Try providers in order and retain valid snapshots for historical reads."""
        if max_age <= timedelta(0):
            raise ValueError("max_age must be positive")
        for provider in (primary, backup):
            try:
                quote = provider.quote(symbol, exchange)
            except Exception:
                continue
            now = clock()
            if now.utcoffset() is None:
                raise ValueError("quote freshness requires a timezone-aware clock")
            if (quote.symbol, quote.exchange) != (symbol, exchange) or quote.fetched_at > now:
                continue
            self.store.write([quote])
            if quote.is_complete and quote.as_of.astimezone(SHANGHAI).date() == now.astimezone(SHANGHAI).date():
                if timedelta(0) <= now - quote.as_of <= max_age:
                    return quote
        return None
