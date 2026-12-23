from app.main import app
from app.routers.market import _identity
from app.routers.stage4b import market_analysis_bars


def test_equity_code_formats_normalize_and_reject_exchange_mismatch():
    assert _identity("300750.SZ") == ("300750", "SZSE")
    assert _identity("600519.SH") == ("600519", "SSE")
    assert _identity("SZ300750") == ("300750", "SZSE")
    try:
        _identity("600519.SZ")
    except ValueError:
        pass
    else:
        raise AssertionError("exchange suffix mismatch must be rejected")


def test_watchlist_and_index_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/market/watchlist" in paths
    assert "/api/v1/market/indexes/{symbol}/bars" in paths
    assert "/api/v1/final-analysis/{query}" in paths


def test_catl_kiT_parquet_bar_history_is_available():
    result = market_analysis_bars("300750.SZ", as_of="2026-12-18T15:00:00+08:00")
    assert result["coverage"] == "available"
    assert len(result["items"]) == 718
    assert result["source"] == "KiT inference_data verified parquet"
    assert result["items"][-1]["indicators"]["boll_mid"] is not None
