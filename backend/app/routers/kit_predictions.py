from datetime import date
from typing import Literal

from fastapi import APIRouter, Query

from app.services.kit_prediction_adapter import KitPredictionAdapter, UsageType

router = APIRouter(prefix="/api/v1/kit/predictions", tags=["kit-historical-predictions"])
_adapter = KitPredictionAdapter()


@router.get("/index")
def list_kit_prediction_index(
    stock_code: str | None = None,
    usage_type: Literal["historical_replay", "retrospective_evaluation"] = "historical_replay",
):
    return _adapter.list_predictions(stock_code=stock_code, usage_type=usage_type, include_paths=False)


@router.get("")
def list_kit_predictions(
    stock_code: str | None = None,
    anchor: date | None = Query(None),
    usage_type: Literal["historical_replay", "retrospective_evaluation"] = "historical_replay",
):
    return _adapter.list_predictions(stock_code=stock_code, anchor=anchor, usage_type=usage_type)


@router.get("/{stock_code}")
def get_stock_kit_predictions(
    stock_code: str,
    anchor: date | None = Query(None),
    usage_type: Literal["historical_replay", "retrospective_evaluation"] = "historical_replay",
):
    return _adapter.list_predictions(stock_code=stock_code, anchor=anchor, usage_type=usage_type)
