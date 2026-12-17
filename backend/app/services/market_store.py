"""Additive SQLite storage for normalized market observations."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from app.market_models import Adjustment, DailyBar, Exchange, MarketRecord, MinuteBar, QuoteSnapshot, utc_text
from app.market_intelligence import MarketBreadthSnapshot, MarketEvent, MarketFeature, StockSectorMapping
from app.security_master import StockMaster, StockUniverseSnapshot


_COMMON = """
    symbol TEXT NOT NULL,
    exchange TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    open TEXT NOT NULL,
    high TEXT NOT NULL,
    low TEXT NOT NULL,
    close TEXT NOT NULL,
    volume INTEGER NOT NULL CHECK (volume >= 0),
    amount TEXT NOT NULL,
    source TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    is_complete INTEGER NOT NULL CHECK (is_complete IN (0, 1)),
    raw_fields TEXT NOT NULL,
    raw_volume_unit TEXT NOT NULL,
    raw_amount_unit TEXT NOT NULL
"""

_BARS = "as_of TEXT, end_at TEXT NOT NULL, adjustment TEXT NOT NULL"
_DAILY = "stock_daily_bars"
_MINUTE = "stock_minute_bars"
_QUOTE = "stock_quote_snapshots"
_PRIMARY_KEYS = {
    _DAILY: "symbol, exchange, source, adjustment, timestamp",
    _MINUTE: "symbol, exchange, source, adjustment, interval_minutes, timestamp",
    _QUOTE: "symbol, exchange, source, as_of",
}


class MarketStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create additive market, intelligence, and security-master tables."""
        with self._connect() as connection:
            connection.execute("BEGIN")
            for table, fields in (
                (_DAILY, _BARS),
                (_MINUTE, _BARS + ", interval_minutes INTEGER NOT NULL CHECK (interval_minutes IN (1,5,15,30,60))"),
                (_QUOTE, "as_of TEXT NOT NULL, prev_close TEXT NOT NULL"),
            ):
                connection.execute(
                    f"CREATE TABLE IF NOT EXISTS {table} ({_COMMON}, {fields}, PRIMARY KEY ({_PRIMARY_KEYS[table]}))"
                )
            connection.execute(f"""
                CREATE INDEX IF NOT EXISTS ix_stock_quote_snapshots_latest
                ON {_QUOTE}(symbol, exchange, as_of DESC, fetched_at DESC)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stock_market_coverage (
                    symbol TEXT NOT NULL, exchange TEXT NOT NULL, source TEXT NOT NULL,
                    interval TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                    expires TEXT,
                    PRIMARY KEY (symbol, exchange, source, interval, start, end)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stock_sector_mappings (
                    symbol TEXT NOT NULL, exchange TEXT NOT NULL, sector_code TEXT,
                    sector_name TEXT, effective_from TEXT NOT NULL, effective_to TEXT,
                    source TEXT NOT NULL, fetched_at TEXT NOT NULL, status TEXT NOT NULL,
                    PRIMARY KEY (symbol, exchange, effective_from, source)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS market_events (
                    event_type TEXT NOT NULL, symbol TEXT NOT NULL, exchange TEXT NOT NULL,
                    event_time TEXT NOT NULL, timestamp TEXT NOT NULL, evidence_json TEXT NOT NULL,
                    threshold_version TEXT NOT NULL, source TEXT NOT NULL, fetched_at TEXT NOT NULL,
                    available_at TEXT, status TEXT NOT NULL,
                    PRIMARY KEY (event_type, symbol, exchange, event_time, threshold_version, source)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS market_breadth_snapshots (
                    timestamp TEXT NOT NULL, event_time TEXT, universe TEXT NOT NULL,
                    universe_count INTEGER NOT NULL, valid_count INTEGER NOT NULL,
                    missing_count INTEGER NOT NULL, excluded_count INTEGER NOT NULL,
                    up_count INTEGER NOT NULL, down_count INTEGER NOT NULL, flat_count INTEGER NOT NULL,
                    limit_up_count INTEGER NOT NULL, limit_down_count INTEGER NOT NULL,
                    coverage_ratio TEXT NOT NULL, up_ratio TEXT NOT NULL, advance_decline INTEGER NOT NULL,
                    up_down_ratio TEXT, source TEXT NOT NULL, fetched_at TEXT NOT NULL,
                    available_at TEXT, status TEXT NOT NULL, PRIMARY KEY (timestamp, universe, source)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS market_features (
                    symbol TEXT NOT NULL, feature_name TEXT NOT NULL, feature_value TEXT,
                    timestamp TEXT NOT NULL, available_at TEXT, source TEXT NOT NULL,
                    status TEXT NOT NULL, calculation_version TEXT NOT NULL,
                    PRIMARY KEY (symbol, feature_name, timestamp, source, calculation_version)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stock_master (
                    symbol TEXT NOT NULL, exchange TEXT NOT NULL, name TEXT NOT NULL,
                    security_type TEXT NOT NULL, list_date TEXT, delist_date TEXT,
                    listing_status TEXT NOT NULL, st_status TEXT NOT NULL, source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL, valid_from TEXT NOT NULL, valid_to TEXT,
                    status TEXT NOT NULL, PRIMARY KEY (symbol, exchange, valid_from, source)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stock_universe_snapshots (
                    trade_date TEXT NOT NULL, universe_type TEXT NOT NULL, total_count INTEGER NOT NULL,
                    valid_count INTEGER NOT NULL, excluded_count INTEGER NOT NULL, source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL, coverage_status TEXT NOT NULL,
                    PRIMARY KEY (trade_date, universe_type, source)
                )
            """)

    def write(self, records: Iterable[MarketRecord], *, coverage: tuple = ()) -> int:
        """Write one transaction and count inserted or superseded observations."""
        applied = 0
        with self._connect() as connection:
            for record in records:
                table = {DailyBar: _DAILY, MinuteBar: _MINUTE, QuoteSnapshot: _QUOTE}[type(record)]
                data = type(record).model_validate(record.model_dump()).model_dump(mode="json")
                for key in ("timestamp", "end_at", "as_of", "fetched_at"):
                    if data.get(key) is not None:
                        data[key] = utc_text(getattr(record, key))
                data["raw_fields"] = json.dumps(data["raw_fields"], ensure_ascii=False, sort_keys=True)
                keys = _PRIMARY_KEYS[table]
                updates = ", ".join(f"{key} = excluded.{key}" for key in data if key not in keys.split(", "))
                cursor = connection.execute(f"""
                    INSERT INTO {table} ({', '.join(data)}) VALUES ({', '.join(':' + key for key in data)})
                    ON CONFLICT ({keys}) DO UPDATE SET {updates}
                    WHERE excluded.is_complete >= {table}.is_complete
                      AND (excluded.as_of IS NULL OR {table}.as_of IS NULL OR excluded.as_of >= {table}.as_of)
                      AND excluded.fetched_at > {table}.fetched_at
                """, data)
                applied += cursor.rowcount
            if coverage:
                connection.executemany("""
                    INSERT INTO stock_market_coverage VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT DO UPDATE SET expires = excluded.expires
                """, coverage)
        return applied

    def missing_ranges(self, identity: tuple[str, str, str, str], start: datetime, end: datetime, now: datetime):
        cursor, boundary = utc_text(start), utc_text(end)
        with self._connect() as connection:
            ranges = connection.execute("""
                SELECT start, end FROM stock_market_coverage
                WHERE symbol = ? AND exchange = ? AND source = ? AND interval = ?
                  AND end > ? AND start < ? AND (expires IS NULL OR expires > ?)
                ORDER BY start, end
            """, (*identity, cursor, boundary, utc_text(now))).fetchall()
        missing = []
        for left, right in ranges:
            if left > cursor:
                missing.append((cursor, left))
            cursor = max(cursor, right)
            if cursor >= boundary:
                break
        if cursor < boundary:
            missing.append((cursor, boundary))
        return [(datetime.fromisoformat(left), datetime.fromisoformat(right)) for left, right in missing]

    def _read(self, model: type[MarketRecord], query: str, args: tuple) -> list:
        with self._connect() as connection:
            rows = connection.execute(query, args).fetchall()
        return [
            model.model_validate({**dict(row), "raw_fields": json.loads(row["raw_fields"])})
            for row in rows
        ]

    def _read_bars(
        self, table: str, model: type[DailyBar] | type[MinuteBar], *, symbol: str, exchange: Exchange,
        source: str, start: datetime, end: datetime, adjustment: Adjustment, interval_minutes: int | None = None,
    ) -> list:
        start_at, end_at = utc_text(start), utc_text(end)
        if start_at >= end_at:
            raise ValueError("bar reads require start < end")
        interval_clause = "AND interval_minutes = ?" if interval_minutes is not None else ""
        identity = (symbol, exchange, source, adjustment)
        if interval_minutes is not None:
            identity += (interval_minutes,)
        return self._read(model, f"""
            SELECT * FROM {table}
            WHERE symbol = ? AND exchange = ? AND source = ? AND adjustment = ? {interval_clause}
              AND timestamp >= ? AND timestamp < ?
            ORDER BY timestamp
        """, (*identity, start_at, end_at))

    def daily(
        self, symbol: str, exchange: Exchange, source: str, start: datetime, end: datetime,
        *, adjustment: Adjustment = "none",
    ) -> list[DailyBar]:
        return self._read_bars(
            _DAILY, DailyBar, symbol=symbol, exchange=exchange, source=source,
            start=start, end=end, adjustment=adjustment,
        )

    def minutes(
        self, symbol: str, exchange: Exchange, source: str, interval_minutes: int, start: datetime, end: datetime,
        *, adjustment: Adjustment = "none",
    ) -> list[MinuteBar]:
        return self._read_bars(
            _MINUTE, MinuteBar, symbol=symbol, exchange=exchange, source=source,
            start=start, end=end, adjustment=adjustment, interval_minutes=interval_minutes,
        )

    def latest_daily_closes(self, symbol: str, exchange: Exchange, now: datetime) -> list[DailyBar]:
        return self._read(DailyBar, f"""
            SELECT * FROM {_DAILY}
            WHERE symbol = ? AND exchange = ? AND source = 'sina_daily' AND adjustment = 'none'
              AND is_complete = 1 AND end_at <= ?
            ORDER BY timestamp DESC LIMIT 2
        """, (symbol, exchange, utc_text(now)))

    def latest_quote(self, symbol: str, exchange: Exchange, *, source: str | None = None) -> QuoteSnapshot | None:
        source_clause = "AND source = ?" if source is not None else ""
        args = (symbol, exchange, source) if source is not None else (symbol, exchange)
        matches = self._read(QuoteSnapshot, f"""
            SELECT * FROM {_QUOTE} WHERE symbol = ? AND exchange = ? AND is_complete = 1 {source_clause}
            ORDER BY as_of DESC, fetched_at DESC, source LIMIT 1
        """, args)
        return matches[0] if matches else None

    def write_intelligence(self, records: Iterable[MarketEvent | MarketFeature | MarketBreadthSnapshot | StockSectorMapping]) -> int:
        applied = 0
        with self._connect() as connection:
            for record in records:
                if isinstance(record, MarketEvent):
                    data = record.model_dump(mode="json")
                    data["evidence_json"] = json.dumps(data.pop("evidence"), ensure_ascii=False, sort_keys=True)
                    table = "market_events"
                    conflict = "event_type, symbol, exchange, event_time, threshold_version, source"
                elif isinstance(record, MarketFeature):
                    data = record.model_dump(mode="json")
                    table = "market_features"
                    conflict = "symbol, feature_name, timestamp, source, calculation_version"
                elif isinstance(record, MarketBreadthSnapshot):
                    data = record.model_dump(mode="json")
                    data["up_down_ratio"] = None if data["up_down_ratio"] is None else str(data["up_down_ratio"])
                    table = "market_breadth_snapshots"
                    conflict = "timestamp, universe, source"
                else:
                    data = record.model_dump(mode="json")
                    table = "stock_sector_mappings"
                    conflict = "symbol, exchange, effective_from, source"
                for key in ("timestamp", "event_time", "available_at", "fetched_at", "effective_from", "effective_to"):
                    if data.get(key) is not None:
                        value = data[key]
                        if isinstance(value, datetime):
                            data[key] = utc_text(value)
                if "feature_value" in data and data["feature_value"] is not None:
                    data["feature_value"] = str(data["feature_value"])
                if "coverage_ratio" in data:
                    data["coverage_ratio"] = str(data["coverage_ratio"])
                    data["up_ratio"] = str(data["up_ratio"])
                cols = list(data)
                update = ", ".join(f"{col}=excluded.{col}" for col in cols if col not in conflict.split(", "))
                cursor = connection.execute(
                    f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':'+c for c in cols)}) "
                    f"ON CONFLICT ({conflict}) DO UPDATE SET {update}", data)
                applied += cursor.rowcount
        return applied

    def list_events(self, symbol: str, start: datetime, end: datetime) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT * FROM market_events WHERE symbol = ? AND event_time >= ? AND event_time < ?
                ORDER BY event_time
            """, (symbol, utc_text(start), utc_text(end))).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["evidence"] = json.loads(item.pop("evidence_json"))
            result.append(item)
        return result

    def write_security_master(self, items: Iterable[StockMaster], snapshot: StockUniverseSnapshot) -> int:
        applied = 0
        with self._connect() as connection:
            for item in items:
                data = item.model_dump(mode="json")
                for key in ("list_date", "delist_date", "valid_from", "valid_to"):
                    if data.get(key) is not None:
                        data[key] = str(data[key])
                data["fetched_at"] = utc_text(item.fetched_at)
                cols = list(data)
                conflict = "symbol, exchange, valid_from, source"
                update = ", ".join(f"{col}=excluded.{col}" for col in cols if col not in conflict)
                applied += connection.execute(
                    f"INSERT INTO stock_master ({', '.join(cols)}) VALUES ({', '.join(':'+c for c in cols)}) "
                    f"ON CONFLICT ({conflict}) DO UPDATE SET {update}", data).rowcount
            data = snapshot.model_dump(mode="json")
            data["trade_date"] = str(snapshot.trade_date)
            data["fetched_at"] = utc_text(snapshot.fetched_at)
            cols = list(data)
            connection.execute(f"INSERT INTO stock_universe_snapshots ({', '.join(cols)}) VALUES ({', '.join(':'+c for c in cols)}) ON CONFLICT DO UPDATE SET total_count=excluded.total_count, valid_count=excluded.valid_count, excluded_count=excluded.excluded_count, fetched_at=excluded.fetched_at, coverage_status=excluded.coverage_status", data)
        return applied

    def list_security_master(self, symbol: str | None = None) -> list[StockMaster]:
        with self._connect() as connection:
            if symbol:
                rows = connection.execute("SELECT * FROM stock_master WHERE symbol = ? ORDER BY valid_from DESC, fetched_at DESC", (symbol,)).fetchall()
            else:
                rows = connection.execute("SELECT * FROM stock_master ORDER BY exchange, symbol, valid_from DESC").fetchall()
        return [StockMaster.model_validate(dict(row)) for row in rows]

    def latest_universe_snapshot(self, universe_type: str = "CN_A_SHARE") -> StockUniverseSnapshot | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM stock_universe_snapshots WHERE universe_type = ? ORDER BY trade_date DESC, fetched_at DESC LIMIT 1",
                (universe_type,),
            ).fetchone()
        return StockUniverseSnapshot.model_validate(dict(row)) if row is not None else None
