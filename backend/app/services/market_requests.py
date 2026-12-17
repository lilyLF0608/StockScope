"""Coordinate bounded upstream requests and SQLite coverage."""

from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from importlib.util import find_spec
import json
import logging
import os
from pathlib import Path
import sqlite3
from threading import Lock
from time import monotonic, sleep

from app.adapters.market_data_adapter import MarketSourceError
from app.market_models import SHANGHAI, utc_text

log = logging.getLogger(__name__)
MAX_QUOTE_AGE = timedelta(seconds=90)
DAILY_WARMUP_SESSIONS = 60
MAX_DAILY_GAP_REQUESTS = 4
DAILY_GAP_RETRY_SECONDS = 30
DAILY_OPEN = time(9, 30)
DAILY_CLOSE = time(15)


def market_data_enabled() -> bool:
    return os.getenv("STOCKSCOPE_MARKET_DATA_ENABLED", "true").strip().lower() not in {
        "0", "false", "no", "off",
    }


@lru_cache(maxsize=1)
def trading_dates() -> frozenset[date]:
    spec = find_spec("akshare")
    if spec is None or not spec.origin:
        return frozenset()
    path = Path(spec.origin).parent / "data" / "calendar.json"
    try:
        return frozenset(date.fromisoformat(value) for value in json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return frozenset()


def market_session(now: datetime) -> str:
    local = now.astimezone(SHANGHAI)
    day, clock = local.date(), local.time()
    dates = trading_dates()
    if day.weekday() >= 5:
        return "closed"
    if dates and min(dates) <= day <= max(dates):
        if day not in dates:
            return "closed"
        if time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15):
            return "trading"
        return "off_hours"
    return "unknown"


def overlaps_minute_session(start: datetime, end: datetime) -> bool:
    day = start.astimezone(SHANGHAI).date()
    while datetime.combine(day, time(), SHANGHAI) < end:
        for opens, closes in ((time(9, 30), time(11, 30)), (time(13), time(15))):
            left = datetime.combine(day, opens, SHANGHAI)
            right = datetime.combine(day, closes, SHANGHAI)
            elapsed = max(0, (start - left).total_seconds())
            offset = int(elapsed // 300) + (elapsed % 300 > 0)
            if left + timedelta(minutes=5 * offset) < min(right, end) and market_session(left) != "closed":
                return True
        day += timedelta(days=1)
    return False


class MarketRequests:
    def __init__(self):
        self.locks = tuple(Lock() for _ in range(64))
        self.providers = {key: Lock() for key in ("sina_history", "sina_quote", "tencent_quote")}
        self.next_attempt = dict.fromkeys(self.providers, 0.0)
        self.cooldown = dict.fromkeys(self.providers, 0.0)
        self.quote_attempts = {}
        self.minute_attempts = {}
        self.daily_gap_cursor = {}
        self.daily_gap_retry = {}

    def lock(self, key):
        return self.locks[hash(key) % len(self.locks)]

    def upstream(self, lane, call):
        if not market_data_enabled():
            raise MarketSourceError("Market provider requests are disabled")
        with self.providers[lane]:
            if monotonic() < self.cooldown[lane]:
                raise MarketSourceError("Market provider is cooling down")
            sleep(max(0, self.next_attempt[lane] - monotonic()))
            try:
                return call()
            except Exception as exc:
                self.cooldown[lane] = monotonic() + 60
                log.warning("market provider %s failed (%s)", lane, type(exc).__name__)
                raise MarketSourceError("Market provider is temporarily unavailable") from exc
            finally:
                self.next_attempt[lane] = monotonic() + 1

    def bars(self, store, provider, code, exchange, interval, start, end, now):
        if interval == "1d":
            return self.daily_bars(store, provider, code, exchange, start, end, now)
        key = (str(store.db_path), code, exchange, interval)
        identity = (code, exchange, "sina_minute", interval)
        args = (code, exchange, "sina_minute", 5)
        origin = min(start, now - timedelta(days=90))
        limit = min(end, now)
        if limit <= start:
            return [], "empty"
        with self.lock(key):
            gaps = [gap for gap in store.missing_ranges(identity, start, limit, now) if overlaps_minute_session(*gap)]
            trouble = False
            if gaps:
                try:
                    if monotonic() >= self.minute_attempts.get(key, 0):
                        rows = self.upstream("sina_history", lambda: provider.minutes(code, exchange))
                        self.minute_attempts[key] = monotonic() + 120
                        if rows:
                            ranges = []
                            for row in sorted(rows, key=lambda item: item.timestamp):
                                if not row.is_complete:
                                    continue
                                if ranges and row.timestamp == ranges[-1][1]:
                                    ranges[-1] = (ranges[-1][0], row.end_at)
                                else:
                                    ranges.append((row.timestamp, row.end_at))
                            store.write(rows, coverage=[
                                (*identity, utc_text(left), utc_text(right), None) for left, right in ranges
                            ])
                except MarketSourceError:
                    trouble = True
            rows = store.minutes(*args, origin, limit)
            missing = store.missing_ranges(identity, start, limit, now)
            missing = [gap for gap in missing if overlaps_minute_session(*gap)]
            visible = any(row.timestamp >= start for row in rows)
            if trouble and not visible:
                raise MarketSourceError("Market history unavailable")
            return rows, "partial" if visible and (missing or trouble) else "available" if visible else "empty"

    def daily_bars(self, store, provider, code, exchange, start, end, now):
        limit = min(end, now)
        if limit <= start:
            return [], "empty"
        dates = trading_dates()
        local_start = start.astimezone(SHANGHAI)
        local_limit = limit.astimezone(SHANGHAI)
        local_now = now.astimezone(SHANGHAI)
        first, last = local_start.date(), local_limit.date()
        if local_start.time() > DAILY_OPEN:
            first += timedelta(days=1)
        if local_limit.time() <= DAILY_OPEN:
            last -= timedelta(days=1)
        if first > last:
            return [], "empty"

        ordered = sorted(dates)
        previous = [day for day in ordered if day < first][-DAILY_WARMUP_SESSIONS:]
        # Only warm up from a calendar span that reaches the visible window.
        if ordered and first > ordered[-1] + timedelta(days=1):
            previous = []
        origin = datetime.combine(previous[0], DAILY_OPEN, SHANGHAI) if previous else start
        expected = previous + [
            day for day in ordered if first <= day <= last
            and datetime.combine(day, DAILY_CLOSE, SHANGHAI) <= local_now
        ]
        calendar_unknown = any(
            day.weekday() < 5 and (not ordered or day < ordered[0] or day > ordered[-1])
            for day in (first + timedelta(days=offset) for offset in range((last - first).days + 1))
        )
        pending_close = first <= local_now.date() <= last and local_now.date() in dates and local_now.time() < DAILY_CLOSE
        source = "sina_daily"
        key = (str(store.db_path), code, exchange, "1d")

        with self.lock(key):
            rows = store.daily(code, exchange, source, origin, limit)
            complete = {row.timestamp.astimezone(SHANGHAI).date() for row in rows if row.is_complete and row.end_at <= now}
            monotonic_now = monotonic()
            retry = self.daily_gap_retry.get(key, {})
            retry = {day: retry_at for day, retry_at in retry.items() if retry_at > monotonic_now}
            self.daily_gap_retry[key] = retry
            gaps = []
            # Missing sessions can share one inclusive upstream range across non-trading days.
            gap_start = None
            for day in expected:
                if day in complete or day in retry:
                    gap_start = None
                    continue
                if gap_start is None:
                    gap_start = day
                    gaps.append((day, day))
                else:
                    gaps[-1] = (gap_start, day)

            cursor = self.daily_gap_cursor.get(key, date.min)
            # Rotate bounded attempts so persistent gaps cannot starve later gaps.
            gaps.sort(key=lambda gap: gap[1] <= cursor)
            for left, right in gaps[:MAX_DAILY_GAP_REQUESTS]:
                try:
                    fetched = self.upstream("sina_history", lambda: provider.daily(code, exchange, left, right))
                except MarketSourceError:
                    break
                requested_dates = {day for day in expected if left <= day <= right}
                retry_at = monotonic() + DAILY_GAP_RETRY_SECONDS
                retry.update((day, retry_at) for day in requested_dates)
                self.daily_gap_cursor[key] = right
                try:
                    store.write(
                        row for row in fetched
                        if (row.symbol, row.exchange, row.source, row.adjustment) == (code, exchange, source, "none")
                        and row.timestamp.astimezone(SHANGHAI).date() in requested_dates
                    )
                except (sqlite3.Error, ValueError):
                    log.exception("daily gap write failed for %s %s–%s", code, left, right)
                    break

            if gaps:
                rows = store.daily(code, exchange, source, origin, limit)
                complete = {row.timestamp.astimezone(SHANGHAI).date() for row in rows if row.is_complete and row.end_at <= now}
            missing = [day for day in expected if day not in complete]
            if calendar_unknown or pending_close or any(day >= first for day in missing):
                return rows, "partial"

            # Reset indicator history after the most recent missing warm-up session.
            if missing:
                origin = datetime.combine(missing[-1], DAILY_CLOSE, SHANGHAI)
            eligible = set(expected)
            rows = [row for row in rows if row.timestamp >= origin and row.timestamp.astimezone(SHANGHAI).date() in eligible]
            return rows, "available" if any(row.timestamp >= start for row in rows) else "empty"

    def quote(self, store, service, primary, backup, code, exchange, now, *, force_refresh=False):
        """Return a cached quote unless this call explicitly requests a one-shot refresh."""
        key = (str(store.db_path), code, exchange, "quote")
        session = market_session(now)
        with self.lock(key):
            latest = store.latest_quote(code, exchange)
            recently_fetched = latest and timedelta(0) <= now - latest.fetched_at < timedelta(seconds=30)
            recently_closed = latest and session in ("closed", "off_hours") and now - latest.as_of < timedelta(days=4)
            current = None
            cache_allows_refresh = force_refresh or not (recently_fetched or recently_closed)
            attempt_allows_refresh = force_refresh or monotonic() >= self.quote_attempts.get(key, 0)
            if cache_allows_refresh and attempt_allows_refresh:
                class LimitedProvider:
                    def __init__(self, provider, source):
                        self.provider, self.source = provider, source

                    def quote(inner, symbol, market):
                        return self.upstream(inner.source, lambda: inner.provider.quote(symbol, market))

                current = service.fresh_quote(
                    code, exchange, LimitedProvider(primary, "sina_quote"), LimitedProvider(backup, "tencent_quote"),
                    max_age=MAX_QUOTE_AGE,
                )
                self.quote_attempts[key] = monotonic() + 30
                latest = current or store.latest_quote(code, exchange)
                now = datetime.now(timezone.utc)
            return latest, session, quote_status(latest, session, now)


def quote_status(quote, session, now):
    if quote is None:
        return "unavailable"
    age = now - quote.as_of
    if session == "trading" and timedelta(0) <= age <= MAX_QUOTE_AGE:
        return "current"
    if session in ("closed", "off_hours") and timedelta(0) <= age < timedelta(days=4):
        return "recent"
    return "stale"
