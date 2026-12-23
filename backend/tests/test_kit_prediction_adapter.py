from datetime import date
from pathlib import Path

import pytest

from app.services.kit_prediction_adapter import KitPredictionAdapter


REAL_PREDICTION_ROOT = Path(r"D:\KiT\phase4_stage2\runs\fixed_batch\predictions")


@pytest.mark.skipif(not REAL_PREDICTION_ROOT.is_dir(), reason="local KiT artifact bundle is not mounted")
def test_all_real_kit_prediction_artifacts_pass_integrity_checks():
    result = KitPredictionAdapter().list_predictions()

    assert result["status"] == "available"
    assert result["count"] == 20
    assert result["rejected_count"] == 0
    identities = {(item["stock_code"], item["anchor_date"]) for item in result["items"]}
    assert len(identities) == 20
    assert all(item["path_count"] == 16 and item["forecast_steps"] == 20 for item in result["items"])
    assert all(item["usage_type"] == "historical_replay" for item in result["items"])
    assert all(item["actual_return"] is None for item in result["items"])


@pytest.mark.skipif(not REAL_PREDICTION_ROOT.is_dir(), reason="local KiT artifact bundle is not mounted")
def test_catl_anchor_lookup_and_retrospective_actuals_are_explicit():
    adapter = KitPredictionAdapter()
    anchor = date(2026, 11, 20)
    replay = adapter.list_predictions(stock_code="300750.SZ", anchor=anchor)
    evaluated = adapter.list_predictions(
        stock_code="300750.SZ", anchor=anchor, usage_type="retrospective_evaluation",
    )

    assert replay["count"] == evaluated["count"] == 1
    forecast = replay["items"][0]
    retrospective = evaluated["items"][0]
    assert forecast["input_start_date"] == "2025-07-30"
    assert forecast["forecast_start_date"] == "2026-11-23"
    assert forecast["forecast_end_date"] == "2026-12-18"
    assert len(forecast["predicted_ohlcv"]) == 16
    assert all(len(path["daily"]) == 20 for path in forecast["predicted_ohlcv"])
    assert all(len(forecast[key]) == 20 for key in ("median_path", "q05_path", "q95_path"))
    assert forecast["actual_return"] is None
    assert retrospective["actual_return"]["20"] == pytest.approx(-0.09869203329369802)
    assert retrospective["path_direction_fraction"]["up"] == 0.8125
    assert retrospective["path_direction_fraction"]["interpretation"] == "uncalibrated_model_path_fraction"
