import pandas as pd
import pytest
from app.services.stage4b_market_analysis import MarketAnalysisError, calculate_indicators, load_daily

def test_indicators_do_not_use_future_rows():
    frame = pd.DataFrame({"datetime": pd.date_range("2026-01-01", periods=70), "open": range(70), "high": range(70), "low": range(70), "close": range(1, 71), "volume": [1] * 70})
    first = calculate_indicators(frame.iloc[:60])
    second = calculate_indicators(frame.iloc[:70])
    assert first["ma5"] != second["ma5"]

def test_missing_parquet_and_phase3_rows_are_explicit(tmp_path, monkeypatch):
    from app.services import intel_store
    monkeypatch.setattr(intel_store, "DEFAULT_DB_PATH", tmp_path / "empty.db")
    with pytest.raises(MarketAnalysisError, match="verified daily bars unavailable"):
        load_daily("300750.SZ", tmp_path)


def test_newer_phase3_rows_are_preferred_without_splicing(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from app.services import intel_store
    from app.services.market_store import MarketStore
    from app.market_models import DailyBar, SHANGHAI

    data_root = tmp_path / "kit"
    data_root.joinpath("ashare", "1d").mkdir(parents=True)
    monkeypatch.setattr(intel_store, "DEFAULT_DB_PATH", tmp_path / "market.db")
    row = DailyBar(symbol="300750", exchange="SZSE", timestamp=datetime(2026, 12, 21, 9, 30, tzinfo=SHANGHAI),
                   end_at=datetime(2026, 12, 21, 15, 0, tzinfo=SHANGHAI), open=10, high=11, low=9, close=10.5,
                   volume=100, amount=1000, source="sina_daily", as_of=datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc),
                   fetched_at=datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc), is_complete=True,
                   raw_fields={"close": "10.5"}, raw_volume_unit="share", raw_amount_unit="CNY", adjustment="none")
    store = MarketStore(intel_store.DEFAULT_DB_PATH)
    store.initialize()
    store.write([row])

    pd.DataFrame([{"datetime": pd.Timestamp("2026-11-20"), "open": 20, "high": 21,
                   "low": 19, "close": 20.5, "volume": 200}]).to_parquet(
        data_root / "ashare" / "1d" / "300750.SZ.parquet", index=False)
    frame = load_daily("300750.SZ", data_root, "2026-12-22T15:00:00+08:00")
    assert frame.attrs["source"] == "StockScope Phase 3 Sina daily history"
    assert frame.attrs["adjustment"] == "none"
    assert frame.iloc[-1]["close"] == 10.5
    assert len(frame) == 1
