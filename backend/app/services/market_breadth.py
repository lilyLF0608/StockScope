"""Build end-of-session breadth from a versioned universe and dated close records."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

from app.market_intelligence import MarketBreadthSnapshot, breadth_counts
from app.market_models import DailyBar, SHANGHAI, utc_text
from app.services.market_requests import DAILY_CLOSE, DAILY_OPEN, trading_dates
from app.services.market_store import MarketStore

SNAPSHOT_DIR = Path(__file__).resolve().parents[3] / "report" / "stage4f4"


def verified_snapshot_breadth(
    trade_date: date, *, data_dir: Path, now: datetime | None = None,
) -> dict:
    """Read the latest immutable accepted snapshot on or before the request date."""
    local = (now or datetime.now(timezone.utc)).astimezone(SHANGHAI)
    last_closed_date = local.date()
    if local.time() < DAILY_CLOSE:
        last_closed_date -= timedelta(days=1)
    cutoff = min(trade_date, last_closed_date)
    candidates = {}
    # The directory beside the market DB is on the production persistent volume.
    for directory in (data_dir / "market_breadth", SNAPSHOT_DIR):
        try:
            paths = sorted(directory.glob("MARKET_BREADTH_*.json"), reverse=True)
        except OSError:
            continue
        for path in paths:
            try:
                snapshot = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(snapshot, dict):
                    continue
                snapshot_date = date.fromisoformat(snapshot.get("trade_date"))
                if (snapshot_date > cutoff or snapshot_date in candidates
                        or path.name != f"MARKET_BREADTH_{snapshot_date:%Y%m%d}.json"):
                    continue
                if _verified_basic(snapshot):
                    candidates[snapshot_date] = snapshot
            except (OSError, ValueError, TypeError):
                continue
    if candidates:
        actual_date = max(candidates)
        snapshot = candidates[actual_date]
        basic = snapshot["BASIC_BREADTH"]
        limit = snapshot.get("LIMIT_BREADTH")
        limits = {
            **(limit if isinstance(limit, dict) else {}),
            "status": "pending_verification",
            "limit_up_count": None,
            "limit_down_count": None,
        }
        return {
            "status": "available",
            "trade_date": actual_date.isoformat(),
            "requested_trade_date": trade_date.isoformat(),
            "fallback_used": actual_date != trade_date,
            "previous_trade_date": snapshot.get("previous_trade_date"),
            "universe": "CN_A_SHARE",
            "universe_count": snapshot.get("universe_count"),
            "valid_count": basic.get("valid_count"),
            "missing_count": basic.get("missing_count"),
            "excluded_count": snapshot.get("excluded_count"),
            "up_count": basic.get("up_count"),
            "down_count": basic.get("down_count"),
            "flat_count": basic.get("flat_count"),
            "advance_count": basic.get("up_count"),
            "decline_count": basic.get("down_count"),
            "unchanged_count": basic.get("flat_count"),
            "limit_up_count": limits["limit_up_count"],
            "limit_down_count": limits["limit_down_count"],
            "up_ratio": basic.get("up_ratio"),
            "up_down_ratio": basic.get("up_down_ratio"),
            "advance_ratio": basic.get("up_ratio"),
            "advance_decline_ratio": basic.get("up_down_ratio"),
            "coverage_ratio": basic.get("coverage_ratio"),
            "source": basic.get("source"),
            "data_version": snapshot.get("data_version"),
            "basic_breadth": basic,
            "limit_breadth": limits,
        }
    return {
        "status": "unavailable", "trade_date": None,
        "requested_trade_date": trade_date.isoformat(), "fallback_used": False,
        "reason": "verified_snapshot_unavailable",
        "basic_breadth": {"status": "unavailable"},
        "limit_breadth": {"status": "pending_verification", "limit_up_count": None, "limit_down_count": None},
        "limit_up_count": None, "limit_down_count": None,
    }


def _verified_basic(snapshot: dict) -> bool:
    basic = snapshot.get("BASIC_BREADTH")
    if not isinstance(basic, dict) or basic.get("status") != "available":
        return False
    total, excluded = snapshot.get("universe_count"), snapshot.get("excluded_count")
    valid = basic.get("valid_count")
    counts = [basic.get(key) for key in ("up_count", "down_count", "flat_count")]
    if not all(type(value) is int and value >= 0 for value in (total, excluded, valid, *counts)):
        return False
    ratio, balance = basic.get("up_ratio"), basic.get("up_down_ratio")
    return (
        total == valid + excluded and valid > 0 and sum(counts) == valid
        and basic.get("missing_count") == 0 and basic.get("coverage_ratio") == 1
        and type(ratio) in (float, int) and 0 <= ratio <= 1
        and ((counts[1] == 0 and balance is None)
             or (counts[1] > 0 and type(balance) in (float, int) and 0 <= balance <= valid))
        and bool(basic.get("source"))
    )


def close_reference(bar):
    """Use the provider's session-specific reference prices and limit regime."""
    fields = bar.raw_fields
    try:
        previous = Decimal(fields["prev_close"])
        if not previous.is_finite() or previous <= 0:
            return None
        if fields.get("price_limit_status") == "no_limit":
            return bar.close - previous, False, False
        if fields.get("price_limit_status") != "bounded":
            return None
        upper, lower = (Decimal(fields[key]) for key in ("limit_up_price", "limit_down_price"))
        if not all(price.is_finite() for price in (upper, lower)) or not 0 < lower < previous < upper:
            return None
        if not lower <= bar.low <= bar.high <= upper:
            return None
        return bar.close - previous, bar.close == upper, bar.close == lower
    except (InvalidOperation, TypeError, KeyError):
        return None


def breadth_for_date(store: MarketStore, trade_date: date | None = None, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(SHANGHAI)
    calendar = trading_dates()
    completed = {day for day in calendar if datetime.combine(day, DAILY_CLOSE, SHANGHAI) <= now}
    selected = trade_date or max(completed, default=None)
    result = {"status": "unavailable", "trade_date": str(selected) if selected else None,
              "universe_count": None, "valid_count": None, "missing_count": None, "coverage_ratio": None,
              "source": "stock_daily_bars:sina_daily/sina_close_daily + stock_universe_snapshots"}
    if not calendar or (trade_date is None and local.date() > max(calendar) + timedelta(days=1)):
        return {**result, "trade_date": None, "reason": "trading_calendar_unavailable"}
    if selected not in completed:
        return {**result, "reason": "session_not_completed"}
    opened = datetime.combine(selected, DAILY_OPEN, SHANGHAI)
    closed = datetime.combine(selected, DAILY_CLOSE, SHANGHAI)
    with store._connect() as connection:
        latest = connection.execute("""
            SELECT * FROM stock_universe_snapshots WHERE universe_type = 'CN_A_SHARE'
            ORDER BY trade_date DESC, fetched_at DESC LIMIT 1
        """).fetchone()
        snapshot = connection.execute("""
            SELECT * FROM stock_universe_snapshots WHERE universe_type = 'CN_A_SHARE'
              AND trade_date = ? AND coverage_status IN ('complete', 'partial') AND fetched_at <= ?
            ORDER BY (coverage_status = 'complete') DESC, fetched_at DESC LIMIT 1
        """, (str(selected), utc_text(now))).fetchone()
        membership = connection.execute("""
            SELECT symbol, exchange FROM stock_master WHERE source = ? AND fetched_at = ?
              AND security_type = 'equity' AND listing_status IN ('listed', 'suspended')
              AND (list_date IS NULL OR list_date <= ?) AND (delist_date IS NULL OR delist_date > ?)
        """, (snapshot["source"], snapshot["fetched_at"], str(selected), str(selected))).fetchall() if snapshot else []
        rows = connection.execute("""
            SELECT * FROM stock_daily_bars WHERE source IN ('sina_daily', 'sina_close_daily') AND adjustment = 'none'
              AND timestamp = ? AND end_at = ? AND is_complete = 1 AND fetched_at <= ?
            ORDER BY source DESC
        """, (utc_text(opened), utc_text(closed), utc_text(now))).fetchall()
    if latest:
        result.update(latest_list_count=latest["total_count"], latest_list_date=latest["trade_date"],
                      latest_list_source=latest["source"], latest_list_status=latest["coverage_status"])
    bars = {}
    for row in rows:
        try:
            bar = DailyBar.model_validate({**dict(row), "raw_fields": json.loads(row["raw_fields"])})
        except ValueError:
            continue
        key = (bar.symbol, bar.exchange)
        if key not in bars or bar.source == "sina_close_daily":
            bars[key] = bar
    result["valid_count"] = len(bars)
    identities = {tuple(row) for row in membership}
    if not snapshot or not identities or len(identities) != snapshot["valid_count"]:
        return {**result, "reason": "universe_version_unavailable" if latest else "stock_master_empty"}
    count = snapshot["total_count"]
    if count != len(identities) + snapshot["excluded_count"]:
        return {**result, "reason": "universe_version_unavailable"}
    version = hashlib.sha256(json.dumps([snapshot["source"], snapshot["fetched_at"], sorted(identities)]).encode()).hexdigest()
    subset = [bars[key] for key in sorted(identities & bars.keys())]
    result.update(universe_count=count, universe_version=version, excluded_count=snapshot["excluded_count"],
                  universe_status=snapshot["coverage_status"],
                  valid_count=len(subset), missing_count=len(identities) - len(subset), coverage_ratio=len(subset) / len(identities))
    if len(subset) != len(identities):
        return {**result, "reason": "incomplete_full_universe_bars"}
    if snapshot["coverage_status"] != "complete":
        return {**result, "reason": "universe_version_unavailable"}
    observations = [close_reference(bar) for bar in subset]
    if any(value is None for value in observations):
        return {**result, "reason": "daily_reference_unavailable"}
    counts = breadth_counts([value[0] for value in observations])
    source = f"{'+'.join(sorted({bar.source for bar in subset}))}+{snapshot['source']}:{version}"
    observation = MarketBreadthSnapshot(
        timestamp=closed, event_time=closed, universe="CN_A_SHARE", universe_count=count,
        missing_count=0, excluded_count=snapshot["excluded_count"],
        limit_up_count=sum(value[1] for value in observations), limit_down_count=sum(value[2] for value in observations),
        coverage_ratio=Decimal(1), source=source, fetched_at=now, available_at=now, **counts,
    )
    store.write_intelligence([observation])
    return {**result, **observation.model_dump(exclude={"timestamp", "event_time", "available_at", "fetched_at"}),
            "fetched_at": utc_text(now), "coverage_ratio": 1.0, "up_ratio": float(observation.up_ratio),
            "up_down_ratio": float(observation.up_down_ratio) if observation.up_down_ratio is not None else None}
