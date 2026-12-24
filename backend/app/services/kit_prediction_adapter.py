"""Read and validate frozen KiT prediction artifacts without loading the model."""

from __future__ import annotations

from datetime import date, datetime
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd


FORECAST_FIELDS = ("open", "high", "low", "close", "volume")
QUANTILES = (("q05", 0.05), ("q25", 0.25), ("q50", 0.50), ("q75", 0.75), ("q95", 0.95))
UsageType = Literal["historical_replay", "retrospective_evaluation"]


class KitPredictionDataError(RuntimeError):
    """Raised when a prediction artifact is missing or fails integrity checks."""


class KitPredictionAdapter:
    def __init__(self, prediction_root: str | Path | None = None, actual_data_root: str | Path | None = None):
        configured_prediction_root = prediction_root or os.getenv("STOCKSCOPE_KIT_PREDICTIONS_ROOT")
        if configured_prediction_root:
            self.prediction_root = Path(configured_prediction_root).expanduser()
        elif os.name == "nt":
            self.prediction_root = Path(r"D:\KiT\phase4_stage2\runs\fixed_batch\predictions")
        else:
            # A Railway volume can be mounted here and overridden explicitly with
            # STOCKSCOPE_KIT_PREDICTIONS_ROOT. Missing mounts remain unavailable.
            self.prediction_root = Path("/data/kit/phase4_stage2/runs/fixed_batch/predictions")
        self.actual_data_root = Path(
            actual_data_root or os.getenv(
                "STOCKSCOPE_KIT_DATA_ROOT",
                r"D:\KiT\phase4_stage2\data" if os.name == "nt" else "/data/kit/phase4_stage2/data",
            )
        )
        self.experiment_path = self._find_experiment_path(self.prediction_root)

    @staticmethod
    def _find_experiment_path(prediction_root: Path) -> Path:
        configured_path = os.getenv("STOCKSCOPE_KIT_EXPERIMENT_PATH")
        if configured_path:
            return Path(configured_path).expanduser()

        current = prediction_root
        for _ in range(8):
            candidate = current / "experiment.json"
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                pass
            parent = current.parent
            if parent == current:
                break
            current = parent

        # Keep a deterministic missing-file path so list_predictions can return
        # unavailable without failing while the router is imported at startup.
        return prediction_root / "experiment.json"

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _parse_datetime(value: str, field: str) -> datetime:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError) as error:
            raise KitPredictionDataError(f"invalid {field}") from error
        if parsed.utcoffset() is None:
            raise KitPredictionDataError(f"{field} must include a timezone")
        return parsed

    @staticmethod
    def _validate_cube(cube: np.ndarray, prediction_id: str) -> None:
        if cube.shape != (16, 20, len(FORECAST_FIELDS)):
            raise KitPredictionDataError(f"unexpected OHLCV shape for {prediction_id}: {cube.shape}")
        if not np.isfinite(cube).all():
            raise KitPredictionDataError(f"non-finite prediction value for {prediction_id}")
        opened, high, low, close, volume = (cube[:, :, index] for index in range(len(FORECAST_FIELDS)))
        legal_bars = (
            (low > 0)
            & (opened > 0)
            & (close > 0)
            & (high > 0)
            & (low <= np.minimum(opened, close))
            & (high >= np.maximum(opened, close))
            & (high >= low)
            & (volume >= 0)
        )
        if not legal_bars.all():
            raise KitPredictionDataError(f"invalid OHLCV relationship for {prediction_id}")

    def _experiment_index(self) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, str], dict[str, Any]]:
        try:
            experiment = json.loads(self.experiment_path.read_text(encoding="utf-8"))
            cases = {(row["code"], row["anchor"][:10]): row for row in experiment["cases"]}
            names = {row["code"]: row["name"] for row in experiment["stocks"]}
            model = experiment["model"]
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
            raise KitPredictionDataError("fixed experiment configuration is unavailable or invalid") from error
        return cases, names, model

    def _read_arrays(self, npz_path: Path, metadata: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
        expected_sha = metadata.get("raw_paths", {}).get("sha256")
        if not expected_sha or self._sha256(npz_path) != expected_sha:
            raise KitPredictionDataError(f"NPZ SHA-256 mismatch: {npz_path.name}")
        try:
            with np.load(npz_path, allow_pickle=False) as archive:
                required = ("pred_feat", "fut_ts", *(f"pred_{field}" for field in FORECAST_FIELDS))
                missing = [key for key in required if key not in archive.files]
                if missing:
                    raise KitPredictionDataError(f"NPZ fields missing: {', '.join(missing)}")
                feature_array = np.asarray(archive["pred_feat"])
                if feature_array.shape != (16, 20, len(FORECAST_FIELDS)) or not np.isfinite(feature_array).all():
                    raise KitPredictionDataError("invalid normalized feature array")
                arrays = [np.asarray(archive[f"pred_{field}"], dtype=np.float64) for field in FORECAST_FIELDS]
                if any(array.shape != (16, 20) for array in arrays):
                    raise KitPredictionDataError("invalid per-field prediction array shape")
                cube = np.stack(arrays, axis=-1)
                future_times = np.asarray(archive["fut_ts"], dtype="datetime64[ns]")
        except (OSError, ValueError, KeyError) as error:
            if isinstance(error, KitPredictionDataError):
                raise
            raise KitPredictionDataError(f"cannot read prediction NPZ {npz_path.name}: {error}") from error

        self._validate_cube(cube, str(metadata.get("prediction_id", npz_path.parent.name)))
        declared_shape = metadata.get("raw_paths", {}).get("shape")
        if declared_shape != list(cube.shape):
            raise KitPredictionDataError("declared raw_paths shape does not match reconstructed OHLCV cube")
        declared_order = metadata.get("raw_paths", {}).get("field_order")
        if declared_order != list(FORECAST_FIELDS):
            raise KitPredictionDataError("declared raw_paths field order is invalid")
        declared_times = [row.get("timestamp") for row in metadata.get("daily", [])]
        if len(declared_times) != 20 or len(np.unique(future_times)) != 20:
            raise KitPredictionDataError("forecast must contain 20 unique dates")
        actual_dates = [pd.Timestamp(value).date().isoformat() for value in future_times]
        metadata_dates = [self._parse_datetime(value, "daily timestamp").date().isoformat() for value in declared_times]
        if actual_dates != metadata_dates or actual_dates != sorted(set(actual_dates)):
            raise KitPredictionDataError("NPZ forecast dates do not match prediction metadata")

        daily = metadata["daily"]
        for day_index, day in enumerate(daily):
            for field_index, field in enumerate(FORECAST_FIELDS):
                computed = np.quantile(cube[:, day_index, field_index], [probability for _, probability in QUANTILES])
                declared = day["ohlcv_quantiles"][field]
                try:
                    values = np.asarray([declared[key] for key, _ in QUANTILES], dtype=np.float64)
                except (KeyError, TypeError, ValueError) as error:
                    raise KitPredictionDataError(f"missing {field} quantiles at forecast step {day_index + 1}") from error
                if not np.isfinite(values).all() or not np.allclose(computed, values, rtol=1e-12, atol=1e-10):
                    raise KitPredictionDataError(f"JSON quantiles differ from NPZ for {field} at step {day_index + 1}")
        return cube, future_times

    def _actual_returns(self, code: str, dates: np.ndarray, anchor_close: float,
                        prediction_adjustment: str | None) -> tuple[dict[str, float], list[dict[str, Any]], dict[str, str]]:
        path = self.actual_data_root / "ashare" / "1d" / f"{code}.parquet"
        manifest_path = self.actual_data_root / "data_manifest.json"
        if not path.is_file():
            raise KitPredictionDataError(f"actual daily bars unavailable for retrospective evaluation: {code}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_key = f"ashare/1d/{code}.parquet"
            expected_hash = manifest["sha256"][manifest_key]
            adjustment = manifest["data"]["adjustment"]
            source = manifest["data"]["source"]
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
            raise KitPredictionDataError("actual daily data manifest is unavailable or invalid") from error
        parquet_hash = self._sha256(path)
        if parquet_hash != expected_hash:
            raise KitPredictionDataError(f"actual daily Parquet SHA-256 mismatch for {code}")
        if prediction_adjustment != adjustment:
            raise KitPredictionDataError("predicted and actual price adjustment modes differ")
        try:
            frame = pd.read_parquet(path, columns=["datetime", "open", "high", "low", "close", "volume"])
            frame["date"] = pd.to_datetime(frame["datetime"]).dt.date.astype(str)
        except (OSError, ValueError, ImportError) as error:
            raise KitPredictionDataError(f"cannot read actual daily bars for {code}: {error}") from error
        if frame["date"].duplicated().any():
            raise KitPredictionDataError(f"duplicate actual trading dates for {code}")
        actual_by_date = {row["date"]: row for row in frame.to_dict("records")}
        requested_dates = [pd.Timestamp(value).date().isoformat() for value in dates]
        if any(day not in actual_by_date for day in requested_dates):
            raise KitPredictionDataError(f"actual forecast-date coverage is incomplete for {code}")
        actual_daily = []
        horizons = {"1": 1, "5": 5, "10": 10, "20": 20}
        result = {}
        for target_date in requested_dates:
            row = actual_by_date[target_date]
            values = [float(row[key]) for key in ("open", "high", "low", "close", "volume")]
            if not all(math.isfinite(value) for value in values) or not (
                values[2] <= min(values[0], values[3]) <= max(values[0], values[3]) <= values[1]
                and values[4] >= 0
            ):
                raise KitPredictionDataError(f"invalid actual OHLCV for {code} on {target_date}")
            actual_daily.append({"date": target_date, **dict(zip(FORECAST_FIELDS, values))})
        for label, step in horizons.items():
            target_date = pd.Timestamp(dates[step - 1]).date().isoformat()
            actual_close = actual_by_date[target_date]["close"]
            if actual_close is None or not math.isfinite(float(actual_close)) or float(actual_close) <= 0:
                raise KitPredictionDataError(f"actual close missing for {code} on {target_date}")
            result[label] = float(actual_close) / anchor_close - 1
        return result, actual_daily, {"source": source, "adjustment": adjustment, "sha256": parquet_hash}

    def _load_one(self, metadata_path: Path, usage_type: UsageType,
                  cases: dict[tuple[str, str], dict[str, Any]], names: dict[str, str],
                  expected_model: dict[str, Any]) -> dict[str, Any]:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("status") != "complete":
            raise KitPredictionDataError("prediction metadata is not complete")
        code = metadata.get("code")
        prediction_at = self._parse_datetime(metadata.get("prediction_at"), "prediction_at")
        cutoff = self._parse_datetime(metadata.get("data_cutoff"), "data_cutoff")
        generated_at = self._parse_datetime(metadata.get("generated_at"), "generated_at")
        if code not in names:
            raise KitPredictionDataError(f"unknown stock code in fixed experiment: {code}")
        experiment_case = cases.get((code, prediction_at.date().isoformat()))
        if experiment_case is None:
            raise KitPredictionDataError(f"prediction does not match a frozen experiment case: {code}/{prediction_at.date()}")
        if cutoff != prediction_at:
            raise KitPredictionDataError("prediction data cutoff differs from anchor")
        model = metadata.get("model", {})
        for key in ("version", "commit", "weights", "step", "checkpoint_sha256"):
            if model.get(key) != expected_model.get(key):
                raise KitPredictionDataError(f"prediction model metadata mismatch: {key}")
        npz_path = metadata_path.parent / metadata.get("raw_paths", {}).get("filename", "")
        if not npz_path.is_file() or npz_path.resolve().parent != metadata_path.parent.resolve():
            raise KitPredictionDataError("prediction NPZ is missing")
        cube, future_times = self._read_arrays(npz_path, metadata)
        if cube.shape[0] != metadata.get("parameters", {}).get("paths") or cube.shape[1] != metadata.get("parameters", {}).get("horizon"):
            raise KitPredictionDataError("prediction parameter counts disagree with NPZ shape")
        if len(metadata["daily"]) != metadata["parameters"]["horizon"]:
            raise KitPredictionDataError("prediction horizon disagrees with daily metadata")
        forecast_start = pd.Timestamp(future_times[0]).date()
        forecast_end = pd.Timestamp(future_times[-1]).date()
        expected_start = date.fromisoformat(experiment_case["future_start"])
        expected_end = date.fromisoformat(experiment_case["future_end"])
        if (forecast_start, forecast_end) != (expected_start, expected_end):
            raise KitPredictionDataError("forecast date range differs from frozen experiment")
        if cutoff.date() >= forecast_start:
            raise KitPredictionDataError("forecast dates do not follow the anchor")
        if metadata.get("raw_paths", {}).get("sha256") != self._sha256(npz_path):
            raise KitPredictionDataError("NPZ hash changed while reading")

        endpoint_close = cube[:, -1, FORECAST_FIELDS.index("close")]
        anchor_close = float(metadata["anchor_close"])
        returns = endpoint_close / anchor_close - 1
        path_fraction = {
            "up": float(np.mean(returns > 0)),
            "down": float(np.mean(returns < 0)),
            "flat": float(np.mean(returns == 0)),
            "interpretation": "uncalibrated_model_path_fraction",
        }
        actual_return = None
        actual_ohlcv = None
        actual_data_provenance = None
        if usage_type == "retrospective_evaluation":
            actual_return, actual_ohlcv, actual_data_provenance = self._actual_returns(
                code, future_times, anchor_close, metadata.get("data", {}).get("adjustment"),
            )

        quantile_paths = {}
        for label, probability in (("q05_path", 0.05), ("median_path", 0.50), ("q95_path", 0.95)):
            values = np.quantile(cube, probability, axis=0)
            quantile_paths[label] = [
                {"date": pd.Timestamp(future_times[index]).date().isoformat(),
                 **{field: float(values[index, field_index]) for field_index, field in enumerate(FORECAST_FIELDS)}}
                for index in range(cube.shape[1])
            ]
        predicted_ohlcv = [
            {"path_index": path_index, "daily": [
                {"date": pd.Timestamp(future_times[step]).date().isoformat(),
                 **{field: float(cube[path_index, step, field_index]) for field_index, field in enumerate(FORECAST_FIELDS)}}
                for step in range(cube.shape[1])
            ]}
            for path_index in range(cube.shape[0])
        ]
        model = metadata["model"]
        runtime = metadata["runtime"]
        return {
            "stock_code": code,
            "stock_name": names[code],
            "anchor_date": prediction_at.isoformat(),
            "input_start_date": experiment_case["ctx_start"],
            "input_end_date": prediction_at.date().isoformat(),
            "forecast_start_date": forecast_start.isoformat(),
            "forecast_end_date": forecast_end.isoformat(),
            "model_name": model["version"],
            "model_commit": model["commit"],
            "checkpoint_hash": model["checkpoint_sha256"],
            "inference_generated_at": generated_at.isoformat(),
            "inference_device": runtime["device_name"],
            "inference_precision": metadata["parameters"]["precision"],
            "prediction_id": metadata["prediction_id"],
            "anchor_close": anchor_close,
            "path_count": int(cube.shape[0]),
            "forecast_steps": int(cube.shape[1]),
            "predicted_ohlcv": predicted_ohlcv,
            **quantile_paths,
            "actual_return": actual_return,
            "actual_ohlcv": actual_ohlcv,
            "actual_data_provenance": actual_data_provenance,
            "price_adjustment": metadata.get("data", {}).get("adjustment"),
            "path_direction_fraction": path_fraction,
            "provenance_status": "verified_artifact",
            "usage_type": usage_type,
            "availability_note": "Generated after the forecast interval ended; historical replay or retrospective evaluation only.",
            "raw_paths_sha256": metadata["raw_paths"]["sha256"],
        }

    def list_predictions(self, *, stock_code: str | None = None, anchor: date | None = None,
                         usage_type: UsageType = "historical_replay", include_paths: bool = True) -> dict[str, Any]:
        normalized_code = self._normalize_code(stock_code) if stock_code is not None else None
        try:
            prediction_root_available = self.prediction_root.is_dir()
        except OSError:
            prediction_root_available = False
        if not prediction_root_available:
            return {"status": "not_run", "reason": "prediction_root_unavailable", "items": [], "rejections": []}
        try:
            cases, names, expected_model = self._experiment_index()
        except KitPredictionDataError as error:
            return {"status": "not_run", "reason": str(error), "items": [], "rejections": []}
        items, rejections = [], []
        try:
            metadata_paths = sorted(self.prediction_root.glob("*/prediction.json"))
        except OSError as error:
            return {"status": "not_run", "reason": f"prediction_root_unavailable: {error}", "items": [], "rejections": []}
        for metadata_path in metadata_paths:
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                code = metadata.get("code")
                raw_anchor = metadata.get("prediction_at", "")
                anchor_day = raw_anchor[:10]
                if normalized_code is not None and code != normalized_code:
                    continue
                if anchor is not None and anchor_day != anchor.isoformat():
                    continue
                item = self._load_one(metadata_path, usage_type, cases, names, expected_model)
                if not include_paths:
                    item.pop("predicted_ohlcv", None)
                    item.pop("actual_ohlcv", None)
                items.append(item)
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, KitPredictionDataError) as error:
                rejections.append({"metadata_file": metadata_path.name, "reason": str(error)})
        items.sort(key=lambda item: (item["stock_code"], item["anchor_date"]))
        status = "available" if items else "unavailable" if rejections else "not_run"
        return {"status": status, "count": len(items),
                "rejected_count": len(rejections), "items": items, "rejections": rejections}

    @staticmethod
    def _normalize_code(code: str) -> str:
        value = code.strip().upper()
        if len(value) == 6 and value.isdigit():
            suffix = "SH" if value.startswith(("6", "9")) else "SZ"
            value = f"{value}.{suffix}"
        if not (len(value) == 9 and value[:6].isdigit() and value[6:] in (".SH", ".SZ")):
            raise ValueError("stock_code must be a six-digit mainland A-share code")
        return value
