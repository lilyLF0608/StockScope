"""Lightweight freshness and event-keyword scoring for the intel feed."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any


SHANGHAI = timezone(timedelta(hours=8))
EVENT_TERMS = (
    "业绩预增", "业绩大增", "业绩预告", "回购", "增持", "减持", "中标", "签约",
    "订单", "获批", "停牌", "复牌", "收购", "并购", "分红", "派息", "重大",
    "涨停", "跌停", "突破", "新高", "诉讼", "处罚", "风险提示", "公告",
)


def hot_score(item: dict[str, Any], now: datetime | None = None) -> float:
    title = str(item.get("title") or "")
    keyword_score = min(3, sum(1 for term in EVENT_TERMS if term in title)) * 5
    try:
        published = datetime.strptime(str(item.get("published_at")), "%Y-%m-%d %H:%M").replace(tzinfo=SHANGHAI)
    except ValueError:
        published = datetime.min.replace(tzinfo=SHANGHAI)
    current = now or datetime.now(SHANGHAI)
    if current.tzinfo is None:
        current = current.replace(tzinfo=SHANGHAI)
    age_hours = max(0.0, (current - published).total_seconds() / 3600)
    freshness_score = max(0.0, 3.0 * (1.0 - age_hours / 24.0))
    source_score = 1.0 if item.get("source") == "cninfo_announcement" else 0.0
    return round(keyword_score + freshness_score + source_score, 2)


def rank_hot(items: list[dict[str, Any]], now: datetime | None = None) -> list[dict[str, Any]]:
    ranked = [{**item, "hot_score": hot_score(item, now)} for item in items]
    return sorted(ranked, key=lambda item: (item["hot_score"], str(item.get("published_at", ""))), reverse=True)
