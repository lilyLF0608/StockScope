from pathlib import Path

import json

from fastapi import APIRouter, Query

from app.adapters.eastmoney_news_adapter import normalize_stock_code
from app.services.fusion_snapshot import build_snapshot
from app.services.stage4d_analysis import AS_OF, generate_report, render_markdown

router = APIRouter(prefix="/api/v1/final-analysis", tags=["stage4d-final-analysis"])
REPORT_ROOT = Path(__file__).resolve().parents[3] / "reports"


@router.get("/{query}/latest")
def latest_report(query: str):
    code = normalize_stock_code(query)
    suffix = "SH" if code.startswith("6") else "SZ"
    path = REPORT_ROOT / f"FINAL_INTEGRATED_ANALYSIS_{code}_{suffix}.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if report.get("stock_code") != f"{code}.{suffix}" or report.get("status") != "complete":
        return None
    try:
        markdown = path.with_suffix(".md").read_text(encoding="utf-8")
    except OSError:
        markdown = report.get("markdown")
    return {**report, "cached": True, "markdown": markdown}


@router.get("/{query}")
def final_analysis(query: str, as_of: str = Query(AS_OF), refresh: bool = False):
    code = normalize_stock_code(query)
    ticker = f"{code}.{'SH' if code.startswith('6') else 'SZ'}"
    report, cached = generate_report(build_snapshot(ticker, as_of), REPORT_ROOT, refresh=refresh)
    return {"cached": cached, "markdown": render_markdown(report), **report}
