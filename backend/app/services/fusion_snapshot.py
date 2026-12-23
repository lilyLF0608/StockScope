"""Read-only, cutoff-aligned evidence shared by the fusion reports."""

from collections import Counter
from contextlib import closing
from datetime import datetime, time, timedelta, timezone
import re
import sqlite3
from urllib.parse import urlsplit

from app.services.intel_store import DEFAULT_DB_PATH
from app.services.stage4b_market_analysis import build_market_analysis
from app.routers.market import build_market_environment, get_market_store
from app.services.text_quantifier import aggregate_quantifications, quantify_text
from app.services.kit_prediction_adapter import KitPredictionAdapter, KitPredictionDataError


BEIJING = timezone(timedelta(hours=8))
SOURCES = ("eastmoney_news", "cninfo_announcement", "tavily_search")


def beijing_time(value: str, *, date_upper_bound: bool = False) -> datetime:
    value = value.strip()
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if len(value) == 10 and date_upper_bound:
        stamp = datetime.combine(stamp.date(), time.max)
    return (stamp if stamp.tzinfo else stamp.replace(tzinfo=BEIJING)).astimezone(BEIJING)


def read_text_rows(code: str) -> tuple[list, dict]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM stock_intel WHERE stock_code = ? ORDER BY id", (code,))
        items = [dict(row) for row in rows]
        runs = [dict(row) for row in db.execute("""
            SELECT s.source, s.status, s.ended_at FROM intel_fetch_sources s
            JOIN intel_fetch_runs r ON r.run_id = s.run_id
            WHERE r.stock_code = ? AND s.ended_at IS NOT NULL
            ORDER BY s.ended_at
        """, (code,))]
    return items, runs


def select_text(rows: list[dict], ticker: str, cutoff: datetime) -> tuple[list, dict]:
    candidates = []
    excluded = Counter()
    for row in rows:
        if row["stock_code"] != ticker[:6] or row["source"] not in SOURCES or row.get("historical_proxy") or row.get("data_status") == "historical_proxy":
            excluded["ineligible_source_or_identity"] += 1
            continue
        try:
            published = beijing_time(row["published_at"], date_upper_bound=True)
            fetched = beijing_time(row["fetched_at"])
            if len(row["fetched_at"]) <= 10:
                raise ValueError
        except (ValueError, TypeError):
            excluded["invalid_timestamp"] += 1
            continue
        if max(published, fetched) > cutoff:
            excluded["after_cutoff"] += 1
            continue
        if row["source"] == "tavily_search" and published.replace(second=0, microsecond=0) == fetched.replace(second=0, microsecond=0):
            excluded["publication_could_be_fetch_time"] += 1
            continue
        candidates.append((published, fetched, row))
    items, urls, titles = [], set(), set()
    for published, fetched, row in sorted(candidates, key=lambda item: (-item[0].timestamp(), SOURCES.index(item[2]["source"]), item[1], item[2]["id"])):
        url = urlsplit(row["url"])
        url_key = (url.netloc.lower(), url.path.rstrip("/"))
        title_key = (published.date(), re.sub(r"[\W_]+", "", row["title"].casefold()))
        if (url_key[0] and url_key in urls) or title_key in titles:
            excluded["duplicate"] += 1
            continue
        urls.add(url_key)
        titles.add(title_key)
        item = quantify_text(stock_code=ticker, source=row["source"], title=row["title"],
                             content=row["clean_content"], url=row["url"],
                             published_at=published.isoformat(), fetched_at=fetched.isoformat())
        item.pop("analysis_at")
        item.update(evidence_id=f"T{row['id']}", raw_content=row["raw_content"],
                    published_at_original=row["published_at"], fetched_at_original=row["fetched_at"])
        items.append(item)
    return items, dict(excluded)


def build_snapshot(ticker: str, as_of: str, *, data_root=None, store=None, prediction_path=None) -> dict:
    cutoff = beijing_time(as_of)
    if cutoff > datetime.now(BEIJING):
        raise ValueError("as_of is after the current time")
    stamp = cutoff.isoformat()
    try:
        rows, runs = read_text_rows(ticker[:6]) if store is None else (store.list_items(ticker[:6]), [])
        items, excluded = select_text(rows, ticker, cutoff)
        text_error = None
    except sqlite3.Error:
        items, excluded, runs, text_error = [], {}, [], "text_store_unavailable"
    summary = aggregate_quantifications(items, ticker, stamp)
    if not items:
        summary.update(sentiment_mean=None, bullish_share=None, bearish_share=None)
    statuses = {source: {"status": "unknown"} for source in SOURCES}
    for run in runs:
        ended = beijing_time(run["ended_at"])
        if ended <= cutoff and run["source"] in statuses:
            statuses[run["source"]] = {"status": run["status"], "ended_at": ended.isoformat()}
    try:
        market = build_market_analysis(ticker, data_root=data_root, as_of=cutoff.replace(tzinfo=None).isoformat(), prediction_path=prediction_path)
        market.pop("generated_at", None)
        market["as_of"] = beijing_time(market["as_of"]).isoformat()
    except (RuntimeError, ValueError, OSError, ImportError):
        market = {"stock_code": ticker, "status": "unavailable", "reason": "daily_data_unavailable_or_invalid"}
    try:
        market_environment = build_market_environment(get_market_store(), cutoff).model_dump(mode="json")
        market_environment.pop("breadth", None)
        market_environment["as_of"] = stamp
    except (RuntimeError, ValueError, OSError, ImportError):
        market_environment = {"status": "unavailable", "as_of": stamp, "indexes": [],
                              "reason": "index_market_data_unavailable"}
    kit_prediction = market.get("kit_prediction", {"status": "not_run"})
    if market.get("status") == "unavailable" and kit_prediction.get("status") == "not_run":
        kit_prediction = {"status": "unavailable", "reason": "market_input_unavailable"}
    if prediction_path is None:
        try:
            matches = KitPredictionAdapter().list_predictions(
                stock_code=ticker, anchor=cutoff.date(), usage_type="historical_replay", include_paths=False,
            )
            if matches.get("count") == 1 and not matches.get("rejected_count"):
                item = matches["items"][0]
                median = item.get("median_path", [])
                q05 = item.get("q05_path", [])
                q95 = item.get("q95_path", [])
                anchor_close = float(item["anchor_close"])
                kit_prediction = {
                    "status": "historical_replay",
                    "usage_type": "historical_replay",
                    "is_live_forecast": False,
                    "prediction_generated_at": item["inference_generated_at"],
                    "anchor_date": item["anchor_date"],
                    "forecast_start_date": item["forecast_start_date"],
                    "forecast_end_date": item["forecast_end_date"],
                    "model_name": item["model_name"],
                    "model_commit": item["model_commit"],
                    "checkpoint_hash": item["checkpoint_hash"],
                    "inference_device": item["inference_device"],
                    "path_count": item["path_count"],
                    "forecast_steps": item["forecast_steps"],
                    "anchor_close": anchor_close,
                    "median_return_20": float(median[-1]["close"] / anchor_close - 1) if median else None,
                    "q05_return_20": float(q05[-1]["close"] / anchor_close - 1) if q05 else None,
                    "q95_return_20": float(q95[-1]["close"] / anchor_close - 1) if q95 else None,
                    "median_path": median,
                    "q05_path": q05,
                    "q95_path": q95,
                    "path_direction_fraction": item["path_direction_fraction"],
                    "provenance_status": item["provenance_status"],
                    "availability_note": item["availability_note"],
                    "raw_paths_sha256": item["raw_paths_sha256"],
                }
        except (KitPredictionDataError, OSError, ValueError):
            kit_prediction = {"status": "not_run", "reason": "no_verified_kit_artifact_for_anchor"}
    elif market.get("kit_prediction", {}).get("status") == "available_metadata_only":
        kit_prediction = {**market["kit_prediction"], "is_live_forecast": False}
    return {"stock_code": ticker, "as_of": stamp, "text_items": items,
            "text_summary": summary, "market_analysis": market,
            "market_environment": market_environment,
            "kit_prediction": kit_prediction,
            "text_quality": {"excluded": excluded, "sources": statuses, "error": text_error}}
