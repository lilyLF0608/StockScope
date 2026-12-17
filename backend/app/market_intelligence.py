"""Models and deterministic analytics for market-environment features."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.market_models import Exchange

FeatureStatus = Literal["available", "partial", "unavailable", "unknown"]


class IndexBar(BaseModel):
    model_config = ConfigDict(frozen=True)
    symbol: str = Field(pattern=r"^[0-9]{6}$")
    exchange: Exchange
    timestamp: datetime
    event_time: datetime | None = None
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int = Field(ge=0)
    amount: Decimal = Field(ge=0)
    source: str
    fetched_at: datetime
    available_at: datetime | None = None
    status: FeatureStatus = "available"


class SectorBar(IndexBar):
    sector_code: str
    sector_name: str


class StockSectorMapping(BaseModel):
    model_config = ConfigDict(frozen=True)
    symbol: str
    exchange: Exchange
    sector_code: str | None
    sector_name: str | None
    effective_from: date
    effective_to: date | None = None
    source: str
    fetched_at: datetime
    status: FeatureStatus = "available"


class MarketBreadthSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    timestamp: datetime
    event_time: datetime | None = None
    universe: str
    universe_count: int = Field(ge=0)
    valid_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)
    up_count: int = Field(ge=0)
    down_count: int = Field(ge=0)
    flat_count: int = Field(ge=0)
    limit_up_count: int = Field(ge=0)
    limit_down_count: int = Field(ge=0)
    coverage_ratio: Decimal = Field(ge=0, le=1)
    up_ratio: Decimal = Field(ge=0, le=1)
    advance_decline: int
    up_down_ratio: Decimal | None = Field(default=None, ge=0)
    source: str
    fetched_at: datetime
    available_at: datetime | None = None
    status: FeatureStatus = "available"


class MarketEvent(BaseModel):
    model_config = ConfigDict(frozen=True)
    event_type: Literal["volume_up", "volume_down", "volume_shrink_up", "volume_shrink_down", "limit_up", "limit_down"]
    symbol: str
    exchange: Exchange
    event_time: datetime
    timestamp: datetime
    evidence: dict[str, str | float | int | None]
    threshold_version: str
    source: str
    fetched_at: datetime
    available_at: datetime | None = None
    status: FeatureStatus = "available"


class MarketFeature(BaseModel):
    model_config = ConfigDict(frozen=True)
    symbol: str
    feature_name: str
    feature_value: Decimal | None
    timestamp: datetime
    available_at: datetime | None = None
    source: str
    status: FeatureStatus
    calculation_version: str


def return_pct(current: Decimal, previous: Decimal) -> Decimal:
    if previous == 0:
        raise ValueError("previous close must be non-zero")
    return (current / previous - 1) * 100


def volume_ratio(volume: int, previous_valid_volumes: list[int]) -> Decimal | None:
    if len(previous_valid_volumes) < 20:
        return None
    average = Decimal(sum(previous_valid_volumes[-20:])) / 20
    return Decimal(volume) / average if average else None


def breadth_counts(changes: list[Decimal | None]) -> dict[str, int | Decimal | None]:
    valid = [value for value in changes if value is not None]
    up = sum(value > 0 for value in valid)
    down = sum(value < 0 for value in valid)
    flat = len(valid) - up - down
    return {"up_count": up, "down_count": down, "flat_count": flat,
            "valid_count": len(valid), "up_ratio": Decimal(up) / len(valid) if valid else None,
            "advance_decline": up - down,
            "up_down_ratio": Decimal(up) / down if down else None}
