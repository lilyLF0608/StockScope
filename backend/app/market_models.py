"""Normalized mainland stock bars and quote snapshots."""

from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


try:
    SHANGHAI = ZoneInfo("Asia/Shanghai")
except ZoneInfoNotFoundError:
    # Windows installations without the optional tzdata wheel still have a
    # fixed UTC+08:00 exchange clock. Keep the API usable until dependencies
    # are installed, without changing serialized timestamps.
    SHANGHAI = timezone(timedelta(hours=8))
Exchange = Literal["SSE", "SZSE", "BSE"]
Adjustment = Literal["none", "qfq", "hfq"]


def utc_text(value: datetime) -> str:
    if value.utcoffset() is None:
        raise ValueError("market time must include a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


class MarketRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    symbol: str = Field(pattern=r"^[0-9]{6}$")
    exchange: Exchange
    timestamp: AwareDatetime
    open: Decimal = Field(gt=0, allow_inf_nan=False)
    high: Decimal = Field(gt=0, allow_inf_nan=False)
    low: Decimal = Field(gt=0, allow_inf_nan=False)
    close: Decimal = Field(gt=0, allow_inf_nan=False)
    volume: int = Field(ge=0, le=2**63 - 1)
    amount: Decimal = Field(ge=0, allow_inf_nan=False)
    source: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    as_of: AwareDatetime | None
    fetched_at: AwareDatetime
    is_complete: bool
    raw_fields: dict[str, str | None] = Field(min_length=1)
    raw_volume_unit: Literal["share", "lot"]
    raw_amount_unit: Literal["CNY", "CNY_10000"]

    @field_validator("timestamp", "as_of", "fetched_at")
    @classmethod
    def normalize_time(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("OHLC prices are outside the low/high bounds")
        if self.timestamp > self.fetched_at or (
            self.as_of is not None and not self.timestamp <= self.as_of <= self.fetched_at
        ):
            raise ValueError("invalid market, provider or acquisition time order")
        return self


class MarketBar(MarketRecord):
    end_at: AwareDatetime
    adjustment: Adjustment = "none"

    @field_validator("end_at")
    @classmethod
    def normalize_end(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_bar(self) -> Self:
        if self.end_at <= self.timestamp:
            raise ValueError("bar end must follow bar start")
        if self.is_complete and self.end_at > (self.as_of or self.fetched_at):
            raise ValueError("complete bar cannot end after its observation")
        return self


class DailyBar(MarketBar):
    @model_validator(mode="after")
    def validate_session(self) -> Self:
        start = self.timestamp.astimezone(SHANGHAI)
        end = self.end_at.astimezone(SHANGHAI)
        if start.date() != end.date() or start.time() != time(9, 30) or end.time() != time(15):
            raise ValueError("daily bar must span one local trading session")
        return self


class MinuteBar(MarketBar):
    interval_minutes: Literal[1, 5, 15, 30, 60]

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        start = self.timestamp.astimezone(SHANGHAI)
        end = self.end_at.astimezone(SHANGHAI)
        if start.date() == end.date() and end - start == timedelta(minutes=self.interval_minutes):
            for opens, closes in ((time(9, 30), time(11, 30)), (time(13), time(15))):
                if opens <= start.time() < end.time() <= closes:
                    minute = start.hour * 60 + start.minute - (opens.hour * 60 + opens.minute)
                    if minute % self.interval_minutes == 0 and not (start.second or start.microsecond):
                        return self
        raise ValueError("minute bar does not align to a trading session")


class QuoteSnapshot(MarketRecord):
    as_of: AwareDatetime
    prev_close: Decimal = Field(gt=0, allow_inf_nan=False)

    @property
    def latest_price(self) -> Decimal:
        return self.close
