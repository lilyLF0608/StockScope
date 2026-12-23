from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from datetime import datetime, timezone
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.adapters.eastmoney_news_adapter import EastmoneyNewsError
from app.adapters.cninfo_announcement_adapter import CninfoAnnouncementError
from app.adapters.tavily_search_adapter import TavilySearchError
from app.routers.intel import router as intel_router
from app.services.intel_scheduler import intel_scheduler

from app.adapters.mock_data_adapter import InvalidSymbolError, UnknownSymbolError
from app.routers.stocks import router as stocks_router
from app.schemas import HealthResponse
from app.adapters.market_data_adapter import MarketSourceError
from app.routers.market import router as market_router
from app.routers.text_quant import router as text_quant_router
from app.routers.stage4b import router as stage4b_router
from app.routers.stage4c import router as stage4c_router
from app.routers.stage4d import router as stage4d_router
from app.routers.kit_predictions import router as kit_predictions_router
from app.routers.market import get_market_store

@asynccontextmanager
async def lifespan(_: FastAPI):
    get_market_store().initialize()
    intel_scheduler.start()
    yield
    await intel_scheduler.stop()


app = FastAPI(
    title="StockScope API",
    description="A 股及境内指数的本地 Mock 行情 API。所有行情数据均为模拟数据。",
    version="1.0.0",
    lifespan=lifespan,
)
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "STOCKSCOPE_CORS_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173,https://stockscope-en5.pages.dev",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(stocks_router)
app.include_router(intel_router)
app.include_router(market_router)
app.include_router(text_quant_router)
app.include_router(stage4b_router)
app.include_router(stage4c_router)
app.include_router(stage4d_router)
app.include_router(kit_predictions_router)


@app.exception_handler(EastmoneyNewsError)
async def eastmoney_error_handler(_: Request, exc: EastmoneyNewsError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"error": {"code": "intel_source_unavailable", "message": str(exc)}})


@app.exception_handler(CninfoAnnouncementError)
async def cninfo_error_handler(_: Request, exc: CninfoAnnouncementError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"error": {"code": "intel_source_unavailable", "message": str(exc)}})


@app.exception_handler(TavilySearchError)
async def tavily_error_handler(_: Request, exc: TavilySearchError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"error": {"code": "intel_source_unavailable", "message": str(exc)}})


@app.exception_handler(MarketSourceError)
async def market_source_error_handler(_: Request, exc: MarketSourceError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"error": {"code": "market_source_unavailable", "message": str(exc)}})


@app.exception_handler(InvalidSymbolError)
async def invalid_symbol_handler(_: Request, exc: InvalidSymbolError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": {"code": "invalid_symbol", "message": str(exc)}})


@app.exception_handler(UnknownSymbolError)
async def unknown_symbol_handler(_: Request, exc: UnknownSymbolError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": {"code": "unknown_symbol", "message": str(exc)}})


@app.exception_handler(ValueError)
async def invalid_parameter_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": {"code": "invalid_parameter", "message": str(exc)}})


@app.exception_handler(RequestValidationError)
async def request_validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    message = errors[0].get("msg", "请求参数无效") if errors else "请求参数无效"
    return JSONResponse(status_code=422, content={"error": {"code": "invalid_parameter", "message": message}})


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"service": "StockScope API", "docs": "/docs"}


@app.get("/api/v1/health", tags=["system"], response_model=HealthResponse)
def health() -> HealthResponse:
    """Service health and explicit mock data source label."""
    return HealthResponse(
        status="ok",
        data_source="mock",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
