"""Quantify current stock text without changing the KiT or market pipelines."""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.adapters.eastmoney_news_adapter import normalize_stock_code
from app.services.intel_cleaner import clean_text
from app.services.llm_client import LLMRequestError, configuration_status, request_json


POSITIVE = ("增长", "上升", "盈利", "分红", "回购", "获批", "中标", "突破", "改善", "增持", "利好", "上涨")
NEGATIVE = ("下降", "亏损", "风险", "处罚", "诉讼", "减持", "下滑", "警示", "暂停", "终止", "利空", "暴跌")
EVENTS = {
    "earnings": ("业绩", "利润", "营收", "财报", "季度", "年度"),
    "dividend": ("分红", "权益分派", "派息"),
    "capital_action": ("回购", "增持", "减持", "股权激励"),
    "product_regulatory": ("获批", "临床", "药品", "产品"),
    "contract": ("中标", "合同", "订单"),
    "risk_legal": ("处罚", "诉讼", "风险", "警示", "监管"),
}


class TextQuantificationError(RuntimeError):
    pass


def _direction(score: float) -> str:
    return "bullish" if score > 0.12 else "bearish" if score < -0.12 else "neutral"


def quantify_text(*, stock_code: str, source: str, title: str, content: str, url: str,
                  published_at: str, fetched_at: str, model: str = "lexicon-v1") -> dict[str, Any]:
    code = normalize_stock_code(stock_code)
    text = clean_text("\n".join((title, content))).strip()
    pos = sum(text.count(word) for word in POSITIVE)
    neg = sum(text.count(word) for word in NEGATIVE)
    score = max(-1.0, min(1.0, (pos - neg) / max(4.0, pos + neg + 2.0)))
    categories = [name for name, words in EVENTS.items() if any(word in text for word in words)] or ["general"]
    impact = min(1.0, 0.25 + 0.12 * len(categories) + 0.03 * min(len(text), 500) / 100)
    uncertainty = "low" if len(text) >= 80 else "high"
    return {
        "schema_version": "stage4a-text-v1", "stock_code": f"{code}.{'SH' if code.startswith('6') else 'SZ'}",
        "source": source, "title": title, "url": url, "published_at": published_at,
        "fetched_at": fetched_at, "analysis_at": datetime.now(timezone.utc).isoformat(),
        "text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(), "model": model,
        "sentiment": {"polarity": round(score, 6), "label": _direction(score), "positive_hits": pos, "negative_hits": neg},
        "direction": _direction(score), "event_categories": categories, "impact": round(impact, 6),
        "impact_objects": ["company", "stock"], "evidence": [{"quote": text[:240], "url": url}],
        "uncertainty": uncertainty, "data_status": "current_observed", "historical_proxy": False,
    }


def llm_available() -> bool:
    return configuration_status()["complete"]


def quantify_with_optional_llm(item: dict[str, Any]) -> dict[str, Any]:
    """Use an OpenAI-compatible endpoint only when explicitly configured.

    The deterministic result remains available if the endpoint is absent or fails.
    """
    result = quantify_text(**{key: item[key] for key in ("stock_code", "source", "title", "content", "url", "published_at", "fetched_at")})
    if not llm_available():
        return result
    messages = [
        {"role": "system", "content": "Return JSON with sentiment polarity -1..1, direction bullish/bearish/neutral, event_categories array, impact 0..1, uncertainty low/medium/high."},
        {"role": "user", "content": item["title"] + "\n" + item["content"][:6000]},
    ]
    try:
        model, result["llm"] = request_json(messages, timeout=20)
        result["model"] = model
    except LLMRequestError as error:
        result["llm_error"] = str(error)
    return result


class TextQuantificationCache:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or os.getenv("STOCKSCOPE_TEXT_QUANT_CACHE", Path(__file__).resolve().parents[2] / "data" / "text_quant_cache"))
        self.root.mkdir(parents=True, exist_ok=True)

    def get_or_compute(self, item: dict[str, Any]) -> dict[str, Any]:
        identity = {k: item.get(k, "") for k in ("stock_code", "source", "title", "content", "url", "published_at", "fetched_at")}
        if llm_available():
            identity["llm_endpoint"] = os.environ["STOCKSCOPE_LLM_ENDPOINT"].strip()
            identity["llm_model"] = os.environ["STOCKSCOPE_LLM_MODEL"].strip()
        key = hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        path = self.root / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        result = quantify_with_optional_llm(item)
        if "llm_error" not in result:
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result


def aggregate_quantifications(records: list[dict[str, Any]], stock_code: str, as_of: str | None = None) -> dict[str, Any]:
    if as_of:
        records = [r for r in records if str(r.get("published_at", "")) <= as_of]
    if not records:
        return {"stock_code": stock_code, "as_of": as_of, "text_count": 0, "sentiment_mean": 0.0, "bullish_share": 0.0, "bearish_share": 0.0, "event_counts": {}, "status": "no_current_text"}
    event_counts: dict[str, int] = {}
    for record in records:
        for event in record.get("event_categories", []): event_counts[event] = event_counts.get(event, 0) + 1
    labels = [r["direction"] for r in records]
    return {"stock_code": stock_code, "as_of": as_of, "text_count": len(records),
            "sentiment_mean": round(sum(r["sentiment"]["polarity"] for r in records) / len(records), 6),
            "bullish_share": round(labels.count("bullish") / len(labels), 6), "bearish_share": round(labels.count("bearish") / len(labels), 6),
            "event_counts": event_counts, "status": "available"}


def combine_with_market(text_summary: dict[str, Any], bars: list[Any], stock_code: str) -> dict[str, Any]:
    closes = [float(getattr(bar, "close", 0)) for bar in bars if float(getattr(bar, "close", 0)) > 0]
    returns = [(closes[i] / closes[i - 1] - 1) for i in range(1, len(closes))]
    market = {"bars": len(closes), "latest_close": closes[-1] if closes else None,
              "return_5d": (closes[-1] / closes[-6] - 1) if len(closes) >= 6 else None,
              "volatility_20d": (sum((r - sum(returns) / len(returns)) ** 2 for r in returns) / len(returns)) ** 0.5 if returns else None}
    text_score = float(text_summary.get("sentiment_mean", 0))
    market_score = max(-1.0, min(1.0, (market["return_5d"] or 0) * 10))
    combined = 0.6 * text_score + 0.4 * market_score
    return {"stock_code": stock_code, "text": text_summary, "market": market,
            "decision": {"score": round(combined, 6), "direction": _direction(combined),
                         "probability_proxy": round(1 / (1 + __import__('math').exp(-4 * combined)), 6),
                         "probability_label": "uncalibrated_score_transform"},
            "status": "available" if closes else "partial"}
