from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.services.kit_prediction_adapter import KitPredictionAdapter


REAL_PREDICTION_ROOT = Path(r"D:\KiT\phase4_stage2\runs\fixed_batch\predictions")


def test_railway_shallow_relative_path_resolves_experiment_without_fixed_parent_depth(tmp_path, monkeypatch):
    volume_root = tmp_path / "volume"
    prediction_root = volume_root / "predictions"
    prediction_root.mkdir(parents=True)
    (volume_root / "experiment.json").write_text(
        json.dumps({"cases": [], "stocks": [], "model": {}}), encoding="utf-8",
    )
    monkeypatch.chdir(volume_root)
    monkeypatch.setenv("STOCKSCOPE_KIT_PREDICTIONS_ROOT", "predictions")
    monkeypatch.delenv("STOCKSCOPE_KIT_EXPERIMENT_PATH", raising=False)

    adapter = KitPredictionAdapter()
    result = adapter.list_predictions()

    assert adapter.prediction_root == Path("predictions")
    assert adapter.experiment_path == Path("experiment.json")
    assert result["status"] == "not_run"
    assert result["count"] == 0
    assert result["rejected_count"] == 0


def test_fastapi_import_does_not_crash_with_shallow_railway_prediction_path(tmp_path):
    backend_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["STOCKSCOPE_KIT_PREDICTIONS_ROOT"] = "predictions"
    environment.pop("STOCKSCOPE_KIT_EXPERIMENT_PATH", None)
    completed = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=backend_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr


def test_linux_railway_mount_path_missing_is_nonfatal(tmp_path, monkeypatch):
    railway_prediction_root = tmp_path / "data" / "kit" / "phase4_stage2" / "runs" / "fixed_batch" / "predictions"
    monkeypatch.setenv("STOCKSCOPE_KIT_PREDICTIONS_ROOT", str(railway_prediction_root))
    monkeypatch.delenv("STOCKSCOPE_KIT_EXPERIMENT_PATH", raising=False)

    adapter = KitPredictionAdapter()
    result = adapter.list_predictions()

    assert result["status"] == "not_run"
    assert result["reason"] == "prediction_root_unavailable"
    assert result["items"] == []


def test_explicit_railway_experiment_path_is_supported(tmp_path, monkeypatch):
    prediction_root = tmp_path / "mounted" / "predictions"
    prediction_root.mkdir(parents=True)
    experiment_path = tmp_path / "config" / "experiment.json"
    experiment_path.parent.mkdir()
    experiment_path.write_text(
        json.dumps({"cases": [], "stocks": [], "model": {}}), encoding="utf-8",
    )
    monkeypatch.setenv("STOCKSCOPE_KIT_PREDICTIONS_ROOT", str(prediction_root))
    monkeypatch.setenv("STOCKSCOPE_KIT_EXPERIMENT_PATH", str(experiment_path))

    adapter = KitPredictionAdapter()
    result = adapter.list_predictions()

    assert adapter.experiment_path == experiment_path
    assert result["status"] == "not_run"
    assert result["items"] == []


def test_missing_kit_volume_degrades_to_unavailable(tmp_path):
    adapter = KitPredictionAdapter(prediction_root=tmp_path / "not-mounted" / "predictions")

    result = adapter.list_predictions()

    assert result == {
        "status": "not_run",
        "reason": "prediction_root_unavailable",
        "items": [],
        "rejections": [],
    }


def test_missing_kit_experiment_degrades_to_unavailable(tmp_path):
    prediction_root = tmp_path / "predictions"
    prediction_root.mkdir()
    adapter = KitPredictionAdapter(prediction_root=prediction_root)

    result = adapter.list_predictions()

    assert result["status"] == "not_run"
    assert result["items"] == []
    assert "experiment configuration is unavailable" in result["reason"]


@pytest.mark.skipif(os.name != "nt", reason="Windows local KiT default applies on Windows")
def test_windows_local_default_prediction_root_remains_configured(monkeypatch):
    monkeypatch.delenv("STOCKSCOPE_KIT_PREDICTIONS_ROOT", raising=False)
    monkeypatch.delenv("STOCKSCOPE_KIT_EXPERIMENT_PATH", raising=False)

    adapter = KitPredictionAdapter()

    assert adapter.prediction_root == REAL_PREDICTION_ROOT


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
