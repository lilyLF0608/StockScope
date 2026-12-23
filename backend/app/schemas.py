from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthResponse(APIModel):
    status: Literal["ok"]
    data_source: Literal["mock"]
    timestamp: str


class StockSearchItem(APIModel):
    symbol: str
    name: str
    market: str
    exchange: str


class StockSearchResponse(APIModel):
    items: list[StockSearchItem]


class QuoteResponse(APIModel):
    symbol: str
    name: str
    market: str
    exchange: str
    price: float = Field(gt=0)
    change: float
    change_pct: float
    open: float = Field(gt=0)
    prev_close: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    volume: int = Field(ge=0)
    turnover: float = Field(ge=0)
    pe: float = Field(ge=0)
    market_cap: float = Field(gt=0)
    is_mock: Literal[True]
    data_source: Literal["mock"]
    timestamp: str


class HistoryPoint(APIModel):
    time: str
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: int = Field(ge=0)


class HistoryResponse(APIModel):
    symbol: str
    range: Literal["1D", "5D", "1M", "1Y"]
    points: list[HistoryPoint]


class ErrorDetail(APIModel):
    code: str
    message: str


class ErrorResponse(APIModel):
    error: ErrorDetail


class IntelFetchRequest(APIModel):
    query: str = Field(min_length=1, max_length=16)


class IntelSourceFetchResult(APIModel):
    source: str
    status: Literal["success", "partial", "failed", "skipped", "pending", "running"]
    started_at: str | None = None
    ended_at: str | None = None
    fetched: int = Field(ge=0)
    inserted: int = Field(ge=0)
    skipped: int = Field(ge=0)
    retries: int = Field(default=0, ge=0)
    error: str | None = None


class IntelFetchResponse(APIModel):
    query: str
    fetched: int = Field(ge=0)
    inserted: int = Field(ge=0)
    skipped: int = Field(ge=0)
    errors: list[str] = Field(default_factory=list)
    run_id: str = ""
    trigger: Literal["manual", "scheduled"] = "manual"
    status: Literal["success", "partial", "failed", "skipped", "running"] = "success"
    started_at: str = ""
    ended_at: str = ""
    source_results: list[IntelSourceFetchResult] = Field(default_factory=list)


class IntelItem(APIModel):
    id: int
    stock_code: str
    source: str
    title: str
    raw_content: str
    clean_content: str
    url: str
    published_at: str
    fetched_at: str
    hot_score: float = 0.0


class IntelListResponse(APIModel):
    total: int = Field(ge=0)
    items: list[IntelItem]


class IntelSchedulerStatus(APIModel):
    enabled: bool
    interval_seconds: int = Field(ge=60)
    stock_codes: list[str]
    last_run_at: str | None = None
    last_inserted: int = Field(ge=0)
    last_error: str | None = None
    last_run_id: str | None = None
    last_status: Literal["success", "partial", "failed", "skipped"] | None = None
    last_source_results: list[IntelSourceFetchResult] = Field(default_factory=list)


class TextQuantifyRequest(APIModel):
    query: str = Field(min_length=1, max_length=16)
    limit: int = Field(default=15, ge=1, le=100)
    as_of: str | None = None
    refresh: bool = True


class TextQuantifyResponse(APIModel):
    stock_code: str
    as_of: str | None = None
    text_count: int = Field(ge=0)
    sentiment_mean: float
    bullish_share: float = Field(ge=0, le=1)
    bearish_share: float = Field(ge=0, le=1)
    event_counts: dict[str, int]
    status: str
    items: list[dict]


class CompositeAnalysisResponse(APIModel):
    stock_code: str
    text: dict
    market: dict
    decision: dict
    status: str
