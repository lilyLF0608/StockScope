from fastapi import FastAPI
from datetime import datetime, timezone
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.adapters.mock_data_adapter import InvalidSymbolError, UnknownSymbolError
from app.routers.stocks import router as stocks_router
from app.schemas import HealthResponse

app = FastAPI(
    title="StockScope API",
    description="A 股及境内指数的本地 Mock 行情 API。所有行情数据均为模拟数据。",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "https://stockscope-en5.pages.dev",
    ],
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.include_router(stocks_router)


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
