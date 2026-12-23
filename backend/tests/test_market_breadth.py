from datetime import date, datetime, timezone

from app.adapters.market_data_adapter import parse_sina_daily
from app.security_master import StockMaster, StockUniverseSnapshot
from app.services import market_breadth
from app.services.market_store import MarketStore
import json


DAY = date(2026, 12, 21)
NOW = datetime(2026, 12, 21, 8, tzinfo=timezone.utc)


def test_breadth_is_unavailable_without_a_real_full_universe(tmp_path, monkeypatch):
    monkeypatch.setattr(market_breadth, "trading_dates", lambda: {DAY})
    store = MarketStore(tmp_path / "market.db")
    store.initialize()
    result = market_breadth.breadth_for_date(store, DAY, now=NOW)
    assert result["status"] == "unavailable"
    assert result["reason"] == "stock_master_empty"
    assert result["coverage_ratio"] is None
    assert result["missing_count"] is None
    assert "up_count" not in result


def test_breadth_requires_completed_session_and_verified_references(tmp_path, monkeypatch):
    monkeypatch.setattr(market_breadth, "trading_dates", lambda: {DAY})
    store = MarketStore(tmp_path / "market.db")
    store.initialize()
    item = StockMaster(symbol="600519", exchange="SSE", name="Fixture", list_date=DAY,
                       source="fixture", fetched_at=NOW, valid_from=DAY)
    universe = StockUniverseSnapshot(trade_date=DAY, universe_type="CN_A_SHARE", total_count=1,
                                     valid_count=1, excluded_count=0, source="fixture",
                                     fetched_at=NOW, coverage_status="complete")
    store.write_security_master([item], universe)
    assert market_breadth.breadth_for_date(store, DAY, now=NOW.replace(hour=6))["reason"] == "session_not_completed"
    assert market_breadth.breadth_for_date(store, DAY, now=NOW)["missing_count"] == 1
    fields = dict(date=str(DAY), open="10", high="11", low="10", close="11", volume="100", amount="1000")
    store.write([parse_sina_daily(fields, item.symbol, item.exchange, NOW.replace(minute=0))])
    result = market_breadth.breadth_for_date(store, DAY, now=NOW)
    assert result["valid_count"] == 1 and result["reason"] == "daily_reference_unavailable"
    fields.update(prev_close="10", limit_up_price="11", limit_down_price="9", price_limit_status="bounded")
    later = NOW.replace(minute=1)
    store.write([parse_sina_daily(fields, item.symbol, item.exchange, later)])
    result = market_breadth.breadth_for_date(store, DAY, now=later)
    assert result["status"] == "available"
    assert result["up_count"] == 1 and result["limit_up_count"] == 1 and result["down_count"] == 0
    assert result["up_down_ratio"] is None
    assert result["universe_version"] in result["source"]
    market_breadth.breadth_for_date(store, DAY, now=later)
    with store._connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM market_breadth_snapshots").fetchone()[0] == 1


def test_verified_snapshot_keeps_basic_available_when_limits_pending(tmp_path, monkeypatch):
    snapshot = tmp_path / "MARKET_BREADTH_20261222.json"
    snapshot.write_text(json.dumps({
        "trade_date": "2026-12-22", "previous_trade_date": "2026-12-21",
        "universe_count": 5583, "excluded_count": 8,
        "BASIC_BREADTH": {"status": "available", "valid_count": 5575, "missing_count": 0,
                          "coverage_ratio": 1, "up_count": 1081, "down_count": 4404,
                          "flat_count": 90, "up_ratio": 0.1939, "up_down_ratio": 0.24546,
                          "source": "verified fixture"},
        "LIMIT_BREADTH": {"status": "unavailable", "limit_up_count": None,
                           "limit_down_count": None},
    }), encoding="utf-8")
    monkeypatch.setattr(market_breadth, "SNAPSHOT_PATH", snapshot)
    result = market_breadth.verified_snapshot_breadth(date(2026, 12, 22))
    assert result["status"] == "available"
    assert result["up_count"] == 1081 and result["limit_up_count"] is None
    assert result["limit_breadth"]["status"] == "pending_verification"
    fallback = market_breadth.verified_snapshot_breadth(date(2026, 12, 23))
    assert fallback["trade_date"] == "2026-12-22"
    assert fallback["requested_trade_date"] == "2026-12-23"
    assert fallback["fallback_used"] is True
