from fastapi import APIRouter, Query

from app.adapters.cninfo_announcement_adapter import CninfoAnnouncementAdapter
from app.adapters.eastmoney_news_adapter import EastmoneyNewsAdapter, normalize_stock_code
from app.adapters.tavily_search_adapter import TavilySearchAdapter
from app.schemas import CompositeAnalysisResponse, TextQuantifyRequest, TextQuantifyResponse
from app.services.intel_store import IntelStore
from app.services.intel_fetch import IntelFetchService
from app.services.text_quantifier import TextQuantificationCache, aggregate_quantifications, combine_with_market

router = APIRouter(prefix="/api/v1/text", tags=["text-quantification"])
store = IntelStore()
cache = TextQuantificationCache()


@router.post("/quantify", response_model=TextQuantifyResponse)
def quantify(payload: TextQuantifyRequest) -> TextQuantifyResponse:
    code = normalize_stock_code(payload.query)
    if payload.refresh:
        cninfo = CninfoAnnouncementAdapter()
        tavily = TavilySearchAdapter(cninfo_adapter=cninfo)
        IntelFetchService(store).run(code, [("eastmoney_news", EastmoneyNewsAdapter()), ("cninfo_announcement", cninfo), ("tavily_search", tavily if tavily.configured else None, "LLM/web search not configured")], trigger="text_quantification", limit=payload.limit)
    rows = store.list_items(code)
    rows = rows[:payload.limit]
    items = []
    for row in rows:
        items.append(cache.get_or_compute({"stock_code": row["stock_code"], "source": row["source"], "title": row["title"], "content": row["clean_content"], "url": row["url"], "published_at": row["published_at"], "fetched_at": row["fetched_at"]}))
    aggregate = aggregate_quantifications(items, f"{code}.{'SH' if code.startswith('6') else 'SZ'}", payload.as_of)
    return TextQuantifyResponse(**aggregate, items=items)


@router.get("/quantify/{query}", response_model=TextQuantifyResponse)
def quantify_get(query: str, limit: int = Query(15, ge=1, le=100), as_of: str | None = None) -> TextQuantifyResponse:
    return quantify(TextQuantifyRequest(query=query, limit=limit, as_of=as_of, refresh=True))


@router.get("/analysis/{query}", response_model=CompositeAnalysisResponse)
def composite_analysis(query: str, limit: int = Query(15, ge=1, le=100)) -> CompositeAnalysisResponse:
    from datetime import date, timedelta
    from app.adapters.market_data_adapter import SinaHistoryAdapter
    text_result = quantify(TextQuantifyRequest(query=query, limit=limit, refresh=True))
    code = normalize_stock_code(query)
    exchange = "SSE" if code.startswith("6") else "SZSE"
    bars = []
    try:
        bars = SinaHistoryAdapter().daily(code, exchange, date.today() - timedelta(days=45), date.today())
    except Exception:
        pass
    result = combine_with_market(text_result.model_dump(), bars, f"{code}.{'SH' if code.startswith('6') else 'SZ'}")
    return CompositeAnalysisResponse(**result)
