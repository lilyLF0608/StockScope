"""Market environment calculations over normalized records."""

from datetime import datetime, timezone
from decimal import Decimal

from app.market_intelligence import MarketBreadthSnapshot, MarketEvent, MarketFeature, breadth_counts, return_pct, volume_ratio

DEFAULT_THRESHOLDS = {"mild": Decimal("1.5"), "obvious": Decimal("2"), "significant": Decimal("3")}
CALCULATION_VERSION = "market-intelligence-v2"


class MarketIntelligenceService:
    def __init__(self, *, thresholds: dict[str, Decimal] | None = None) -> None:
        self.thresholds = thresholds or DEFAULT_THRESHOLDS.copy()

    def relative_features(self, stock_bar, benchmark_bar, sector_bar=None) -> list[MarketFeature]:
        stock_return = return_pct(stock_bar.close, stock_bar.previous_close)
        benchmark_return = return_pct(benchmark_bar.close, benchmark_bar.previous_close)
        values = [("stock_return_pct", stock_return), ("index_return_pct", benchmark_return),
                  ("relative_index_return_pct", stock_return - benchmark_return)]
        if sector_bar is not None:
            sector_return = return_pct(sector_bar.close, sector_bar.previous_close)
            values.extend([("sector_return_pct", sector_return),
                           ("relative_sector_return_pct", stock_return - sector_return)])
        return [MarketFeature(symbol=stock_bar.symbol, feature_name=name, feature_value=value,
                              timestamp=stock_bar.timestamp, available_at=stock_bar.available_at,
                              source=stock_bar.source, status="available",
                              calculation_version=CALCULATION_VERSION) for name, value in values]

    def volume_event(self, bar, previous_valid_volumes: list[int], previous_close: Decimal | None, *, interval: str) -> MarketEvent | None:
        if interval != "1d" or not bar.is_complete or bar.volume <= 0:
            return None
        baseline = previous_valid_volumes[-20:]
        if previous_close is None or not previous_close.is_finite() or previous_close <= 0 or any(v <= 0 for v in baseline):
            return None
        direction = "up" if bar.close > previous_close else "down" if bar.close < previous_close else "flat"
        if direction == "flat":
            return None
        ratio = volume_ratio(bar.volume, baseline)
        if ratio is None or (Decimal("1") <= ratio < self.thresholds["mild"]):
            return None
        change = return_pct(bar.close, previous_close)
        prefix = "volume" if ratio >= self.thresholds["mild"] else "volume_shrink"
        event_type = f"{prefix}_{direction}"
        return MarketEvent(event_type=event_type, symbol=bar.symbol, exchange=bar.exchange,
                           event_time=bar.end_at, timestamp=bar.timestamp,
                           evidence={"volume_ratio": float(ratio), "change_pct": float(change),
                                     "direction": direction, "interval": interval, "is_complete": 1,
                                     "previous_close": float(previous_close), "close": float(bar.close),
                                     "volume": bar.volume, "average_volume": float(Decimal(sum(baseline)) / 20)},
                           threshold_version=CALCULATION_VERSION, source=bar.source,
                           fetched_at=bar.fetched_at, available_at=max(bar.end_at, bar.fetched_at), status="available")

    def breadth(self, changes: list[Decimal | None], *, universe: str, timestamp: datetime,
                source: str, excluded_count: int = 0) -> MarketBreadthSnapshot:
        counts = breadth_counts(changes)
        valid_count = int(counts["valid_count"])
        universe_count = len(changes) + excluded_count
        return MarketBreadthSnapshot(timestamp=timestamp, event_time=timestamp, universe=universe,
            universe_count=universe_count, valid_count=valid_count,
            missing_count=universe_count - valid_count - excluded_count,
            excluded_count=excluded_count, up_count=int(counts["up_count"]),
            down_count=int(counts["down_count"]), flat_count=int(counts["flat_count"]),
            limit_up_count=0, limit_down_count=0,
            coverage_ratio=Decimal(valid_count) / universe_count if universe_count else Decimal(0),
            up_ratio=counts["up_ratio"] or Decimal(0), advance_decline=int(counts["advance_decline"]),
            up_down_ratio=counts["up_down_ratio"], source=source,
            fetched_at=datetime.now(timezone.utc), status="available" if universe_count and valid_count == universe_count else "partial")
