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
