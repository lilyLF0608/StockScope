"""Security master and universe snapshot contracts."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.market_models import Exchange

SecurityType = Literal["equity"]
ListingStatus = Literal["listed", "suspended", "delisted", "unknown"]
STStatus = Literal["normal", "st", "*st", "unknown"]


class StockMaster(BaseModel):
    model_config = ConfigDict(frozen=True)
    symbol: str = Field(pattern=r"^[0-9]{6}$")
    exchange: Exchange
    name: str
    security_type: SecurityType = "equity"
    list_date: date | None
    delist_date: date | None = None
    listing_status: ListingStatus = "listed"
    st_status: STStatus = "unknown"
    source: str
    fetched_at: datetime
    valid_from: date
    valid_to: date | None = None
    status: Literal["available", "partial", "unknown"] = "available"


class StockUniverseSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    trade_date: date
    universe_type: Literal["CN_A_SHARE"]
    total_count: int = Field(ge=0)
    valid_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)
    source: str
    fetched_at: datetime
    coverage_status: Literal["complete", "partial", "unavailable"]
