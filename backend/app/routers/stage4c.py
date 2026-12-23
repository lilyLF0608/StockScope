from fastapi import APIRouter, Query
from app.services.stage4c_fusion import build_fusion_report

router = APIRouter(prefix="/api/v1/fusion", tags=["stage4c-fusion"])

@router.get("/{query}")
def fusion_report(query: str, as_of: str = Query(...), prediction_path: str | None = None):
    return build_fusion_report(query, as_of, prediction_path=prediction_path)
