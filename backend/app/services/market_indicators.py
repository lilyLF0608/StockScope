"""Pure technical-indicator calculations over ordered completed bars."""

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from itertools import groupby
from typing import TypedDict

from app.market_models import DailyBar, SHANGHAI


class IndicatorPoint(TypedDict):
    timestamp: str
    ma5: Decimal | None
    ma10: Decimal | None
    ma20: Decimal | None
    ma60: Decimal | None
    dif: Decimal | None
    dea: Decimal | None
    macd: Decimal | None
    rsi6: Decimal | None
    rsi12: Decimal | None
    rsi24: Decimal | None


def calculate_daily_indicators(
    bars: Iterable[DailyBar], sessions: Iterable[date], now: datetime,
) -> list[IndicatorPoint]:
    """Warm up each contiguous run of confirmed daily closes independently."""
    positions = {day: index for index, day in enumerate(sorted(sessions))}
    confirmed = []
    for bar in sorted(bars, key=lambda bar: bar.timestamp):
        day = bar.timestamp.astimezone(SHANGHAI).date()
        if day in positions and bar.is_complete and bar.end_at <= now and bar.fetched_at <= now:
            confirmed.append((positions[day], bar))
    return [
        point
        for _, run in groupby(enumerate(confirmed), key=lambda item: item[1][0] - item[0])
        for point in calculate_indicators(bar for _, (_, bar) in run)
    ]


def _sma(values: list[Decimal], period: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(values)
    for index in range(period - 1, len(values)):
        result[index] = sum(values[index - period + 1:index + 1], Decimal(0)) / period
    return result


def _ema(values: list[Decimal], period: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(values)
    if len(values) < period:
        return result
    current = sum(values[:period], Decimal(0)) / period
    result[period - 1] = current
    multiplier = Decimal(2) / Decimal(period + 1)
    for index in range(period, len(values)):
        current = (values[index] - current) * multiplier + current
        result[index] = current
    return result


def _rsi(values: list[Decimal], period: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(values)
    if len(values) <= period:
        return result
    gains = [max(values[index] - values[index - 1], Decimal(0)) for index in range(1, len(values))]
    losses = [max(values[index - 1] - values[index], Decimal(0)) for index in range(1, len(values))]
    average_gain = sum(gains[:period], Decimal(0)) / period
    average_loss = sum(losses[:period], Decimal(0)) / period

    def value() -> Decimal:
        if average_loss == 0:
            return Decimal(100) if average_gain > 0 else Decimal(0)
        return Decimal(100) - Decimal(100) / (Decimal(1) + average_gain / average_loss)

    result[period] = value()
    for index in range(period + 1, len(values)):
        average_gain = (average_gain * (period - 1) + gains[index - 1]) / period
        average_loss = (average_loss * (period - 1) + losses[index - 1]) / period
        result[index] = value()
    return result


def calculate_indicators(bars: Iterable[object]) -> list[IndicatorPoint]:
    """Calculate indicators in timestamp order without mutating bar objects."""
    ordered = sorted(bars, key=lambda bar: bar.timestamp)
    completed = [bar for bar in ordered if bar.is_complete]
    completed_positions = {id(bar): index for index, bar in enumerate(completed)}
    closes = [Decimal(bar.close) for bar in completed]
    ma = {period: _sma(closes, period) for period in (5, 10, 20, 60)}
    ema12, ema26 = _ema(closes, 12), _ema(closes, 26)
    dif: list[Decimal | None] = [
        left - right if left is not None and right is not None else None
        for left, right in zip(ema12, ema26)
    ]
    dea_values = [value for value in dif if value is not None]
    dea_compact = _ema(dea_values, 9)
    dea: list[Decimal | None] = [None] * len(closes)
    compact_index = 0
    for index, value in enumerate(dif):
        if value is not None:
            signal = dea_compact[compact_index]
            dea[index] = signal
            compact_index += 1
    rsi = {period: _rsi(closes, period) for period in (6, 12, 24)}
    result: list[IndicatorPoint] = []
    for index, bar in enumerate(ordered):
        completed_index = completed_positions.get(id(bar))
        point: IndicatorPoint = {
            "timestamp": bar.timestamp.isoformat(), "ma5": None, "ma10": None,
            "ma20": None, "ma60": None, "dif": None, "dea": None, "macd": None,
            "rsi6": None, "rsi12": None, "rsi24": None,
        }
        if completed_index is not None:
            point.update({
                "ma5": ma[5][completed_index], "ma10": ma[10][completed_index],
                "ma20": ma[20][completed_index], "ma60": ma[60][completed_index],
                "dif": dif[completed_index], "dea": dea[completed_index],
                "macd": (dif[completed_index] - dea[completed_index]) * 2
                if dif[completed_index] is not None and dea[completed_index] is not None else None,
                "rsi6": rsi[6][completed_index],
                "rsi12": rsi[12][completed_index],
                "rsi24": rsi[24][completed_index],
            })
        result.append(point)
    return result
