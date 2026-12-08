from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.adapters.cninfo_announcement_adapter import CninfoAnnouncementAdapter
from app.adapters.eastmoney_news_adapter import EastmoneyNewsAdapter, normalize_stock_code
from app.adapters.tavily_search_adapter import TavilySearchAdapter
from app.schemas import IntelFetchRequest, IntelFetchResponse, IntelListResponse, IntelSchedulerStatus
from app.services.intel_fetch import IntelFetchService
from app.services.intel_ranking import hot_score, rank_hot
from app.services.intel_scheduler import intel_scheduler
from app.services.intel_store import IntelStore


router = APIRouter(prefix="/api/v1/intel", tags=["stock-intel"])
_store = IntelStore()
_adapter = EastmoneyNewsAdapter()
_cninfo_adapter = CninfoAnnouncementAdapter()
_tavily_adapter = TavilySearchAdapter(cninfo_adapter=_cninfo_adapter)


def get_intel_store() -> IntelStore:
    return _store


def get_eastmoney_adapter() -> EastmoneyNewsAdapter:
    return _adapter


def get_cninfo_adapter() -> CninfoAnnouncementAdapter:
    return _cninfo_adapter


def get_tavily_adapter() -> TavilySearchAdapter:
    return _tavily_adapter


@router.post("/fetch", response_model=IntelFetchResponse)
def fetch_intel(
    payload: IntelFetchRequest,
    store: IntelStore = Depends(get_intel_store),
    adapter: EastmoneyNewsAdapter = Depends(get_eastmoney_adapter),
    cninfo_adapter: CninfoAnnouncementAdapter = Depends(get_cninfo_adapter),
    tavily_adapter: TavilySearchAdapter = Depends(get_tavily_adapter),
) -> IntelFetchResponse:
    stock_code = normalize_stock_code(payload.query)
    tavily_source = tavily_adapter if tavily_adapter.configured else None
    tavily_skip_reason = None if tavily_source else "未配置 TAVILY_API_KEY，已跳过搜索"
    result = IntelFetchService(store).run(stock_code, [
        ("eastmoney_news", adapter),
        ("cninfo_announcement", cninfo_adapter),
        ("tavily_search", tavily_source, tavily_skip_reason),
    ], trigger="manual", limit=15)
    return IntelFetchResponse(
        query=result["stock_code"], fetched=result["fetched"], inserted=result["inserted"],
        skipped=result["skipped"], errors=result["errors"], run_id=result["run_id"],
        trigger=result["trigger"], status=result["status"], started_at=result["started_at"],
        ended_at=result["ended_at"], source_results=result["source_results"],
    )


@router.get("/runs/{run_id}", response_model=IntelFetchResponse)
def get_intel_fetch_run(run_id: str, store: IntelStore = Depends(get_intel_store)) -> IntelFetchResponse:
    result = store.get_fetch_run(run_id)
    if result is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="抓取批次不存在")
    return IntelFetchResponse(
        query=result["stock_code"], fetched=result["fetched"], inserted=result["inserted"],
        skipped=result["skipped"], errors=result["errors"], run_id=result["run_id"],
        trigger=result["trigger"], status=result["status"], started_at=result["started_at"],
        ended_at=result["ended_at"] or "", source_results=result["source_results"],
    )


@router.get("", response_model=IntelListResponse)
def list_intel(
    query: str = Query(default="", max_length=16),
    source: Literal["all", "news", "announcement", "search"] = "all",
    sort: Literal["time", "hot"] = "time",
    limit: int = Query(default=50, ge=1, le=200),
    store: IntelStore = Depends(get_intel_store),
) -> IntelListResponse:
    stock_code = normalize_stock_code(query) if query else None
    source_map = {"news": "eastmoney_news", "announcement": "cninfo_announcement", "search": "tavily_search"}
    items = store.list_items(stock_code)
    if source in source_map:
        items = [item for item in items if item["source"] == source_map[source]]
    if sort == "hot":
        items = rank_hot(items)
    else:
        items.sort(key=lambda item: str(item.get("published_at", "")), reverse=True)
    items = items[:limit]
    for item in items:
        item["hot_score"] = hot_score(item)
    return IntelListResponse(total=len(items), items=items)


@router.get("/scheduler", response_model=IntelSchedulerStatus)
def get_scheduler_status() -> IntelSchedulerStatus:
    return IntelSchedulerStatus(**intel_scheduler.status())
