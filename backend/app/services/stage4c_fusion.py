"""Traceable fusion of current text, market and KiT evidence."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.adapters.eastmoney_news_adapter import normalize_stock_code
from app.services.intel_store import IntelStore
from app.services.llm_client import LLMRequestError, request_json
from app.services.text_quantifier import llm_available
from app.services.fusion_snapshot import build_snapshot


class FusionError(RuntimeError):
    pass


def _ticker(code: str) -> str:
    value = normalize_stock_code(code)
    return f"{value}.{'SH' if value.startswith('6') else 'SZ'}"


def _signals(text: dict[str, Any], market: dict[str, Any], kit: dict[str, Any],
             environment: dict[str, Any] | None = None) -> dict[str, Any]:
    value = text.get("sentiment_mean")
    text_direction = "unavailable" if value is None else "bullish" if value > 0.12 else "bearish" if value < -0.12 else "neutral"
    indicators = market.get("technical_indicators", {})
    close = market.get("market_data", {}).get("latest_close")
    ma20 = indicators.get("ma20")
    technical = "unavailable" if close is None or ma20 is None else "bullish" if close > ma20 else "bearish" if close < ma20 else "neutral"
    indexes = (environment or {}).get("indexes", [])
    market_day = str(market.get("market_data", {}).get("latest_datetime") or "")[:10]
    index_days = {item.get("trade_date") for item in indexes if item.get("status") == "available"}
    index_returns = [item["return_pct"] for item in indexes
                     if item.get("status") == "available" and item.get("return_pct") is not None
                     and len(index_days) == 1 and (not market_day or item.get("trade_date") == market_day)]
    environment_mean = sum(index_returns) / len(index_returns) if index_returns else None
    environment_direction = ("unavailable" if environment_mean is None else
                             "bullish" if environment_mean > 0.15 else
                             "bearish" if environment_mean < -0.15 else "neutral")
    directions = {text_direction, technical, environment_direction} - {"unavailable"}
    agreement = "divergent" if directions == {"bullish", "bearish"} else "consistent" if directions in ({"bullish"}, {"bearish"}) else "uncertain"
    missing = [name for name, direction in (("text", text_direction), ("market", technical),
                                             ("market_environment", environment_direction)) if direction == "unavailable"]
    kit_status = kit.get("status", "unavailable")
    kit_return = kit.get("median_return_20")
    kit_direction = ("unavailable" if kit_return is None else "bullish" if kit_return > 0.01
                     else "bearish" if kit_return < -0.01 else "neutral")
    control = {"status": "unavailable" if kit_direction == "unavailable" else "available",
               "direction": kit_direction, "median_return_20": kit_return,
               "q05_return_20": kit.get("q05_return_20"), "q95_return_20": kit.get("q95_return_20"),
               "path_up_fraction": kit.get("path_direction_fraction", {}).get("up"),
               "path_fraction_interpretation": kit.get("path_direction_fraction", {}).get("interpretation"),
               "usage_type": kit.get("usage_type"), "is_live_forecast": kit.get("is_live_forecast", False),
               "formula": "direction=sign(median_return_20) with ±1pp neutral band; path fraction is descriptive only"}
    score_components = []
    if text_direction != "unavailable": score_components.append(("text", float(value), 0.35))
    if technical != "unavailable": score_components.append(("technical", {"bullish": 1, "bearish": -1, "neutral": 0}[technical], 0.25))
    if kit_direction != "unavailable":
        score_components.append(("kit", max(-1.0, min(1.0, float(kit_return) / 0.10)), 0.40))
    weight_total = sum(weight for _, _, weight in score_components)
    fused_score = sum(score * weight for _, score, weight in score_components) / weight_total if weight_total else None
    fused_direction = ("unavailable" if fused_score is None else "bullish" if fused_score > 0.12
                       else "bearish" if fused_score < -0.12 else "neutral")
    active_directions = {direction for direction in (text_direction, technical, kit_direction) if direction not in ("unavailable", "neutral")}
    fusion_conflict = "conflict" if len(active_directions) > 1 else "aligned" if len(active_directions) == 1 else "uncertain"
    decision_fusion = {"direction": fused_direction, "score": fused_score, "conflict": fusion_conflict,
                       "components": [{"name": name, "score": score, "weight": weight} for name, score, weight in score_components],
                       "weights": {"text": 0.35, "technical": 0.25, "kit": 0.40},
                       "formula": "renormalized weighted mean of text polarity, technical direction and clipped KiT median 20-day return / 10%; no probability",
                       "data_quality": "complete" if len(score_components) == 3 else "partial"}
    return {"text_sentiment": {"direction": text_direction, "value": value},
            "text_events": {"event_counts": text.get("event_counts", {}), "direction": text_direction},
            "technical": {"direction": technical, "basis": "latest close versus MA20"},
            "market_environment": {"direction": environment_direction,
                                   "mean_index_return_pct": environment_mean,
                                   "available_index_count": len(index_returns),
                                   "reference_only": True,
                                   "causal_relationship_established": False},
            "kit": {"status": kit_status, "artifact_status": kit_status,
                    "is_forecast": kit.get("is_live_forecast", False)},
            "control_signal": control, "decision_fusion": decision_fusion,
            "consistency": agreement, "missing": [*missing] + ([] if kit_direction != "unavailable" else ["kit_prediction"])}


def _llm_report(evidence: dict[str, Any]) -> dict[str, Any]:
    if not llm_available():
        return {"status": "not_configured", "provider": None, "content": None, "reason": "STOCKSCOPE_LLM_ENDPOINT, STOCKSCOPE_LLM_API_KEY and STOCKSCOPE_LLM_MODEL are not all configured"}
    prompt = {"task": "Use only the supplied evidence. Return JSON with overview, trend, risks, signal_consistency, limitations. Never invent missing KiT or market data. Treat broad-index moves as context and correlation only, never claim causation. Cite evidence keys for each claim.", "evidence": evidence}
    messages = [
        {"role": "system", "content": "You are a financial evidence summarizer. Every claim must cite an evidence key. Missing signals must remain missing."},
        {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
    ]
    try:
        model, content = request_json(messages, timeout=30)
    except LLMRequestError as error:
        return {"status": "failed", "provider": None, "content": None, "reason": str(error)}
    return {"status": "generated", "provider": model, "content": content}


def _markdown(report: dict[str, Any]) -> str:
    text = report["text_summary"]; market = report["market_analysis"]; sig = report["signals"]
    return "\n".join([f"# {report['stock_code']} 场内外综合研判", "", f"分析时点：{report['as_of']}", "", "## 盘面与技术指标", json.dumps(market, ensure_ascii=False, indent=2), "", "## 文本情报", json.dumps(text, ensure_ascii=False, indent=2), "", "## 信号", json.dumps(sig, ensure_ascii=False, indent=2), "", "## LLM研判", json.dumps(report['llm_report'], ensure_ascii=False, indent=2), "", "## 局限", "KiT 未运行时不生成 KiT 结论。所有缺失来源保留为 unavailable，不按零值处理。"])


def build_fusion_report(code: str, as_of: str, *, data_root: str | Path | None = None, store: IntelStore | None = None, prediction_path: str | None = None, output_root: str | Path | None = None) -> dict[str, Any]:
    ticker = _ticker(code)
    evidence = build_snapshot(ticker, as_of, data_root=data_root, store=store, prediction_path=prediction_path)
    as_of = evidence["as_of"]
    items, text_summary, market, kit = (evidence[key] for key in ("text_items", "text_summary", "market_analysis", "kit_prediction"))
    environment = evidence.get("market_environment", {"status": "unavailable", "indexes": []})
    report = {"schema_version": "stage4c-fusion-v1", "stock_code": ticker, "as_of": as_of, "generated_at": datetime.now(timezone.utc).isoformat(), "text_summary": text_summary, "market_analysis": market, "market_environment": environment, "signals": _signals(text_summary, market, kit, environment), "llm_report": _llm_report(evidence), "data_quality": {"text_count": len(items), "text_status": text_summary.get("status"), "market_status": market.get("data_quality", {}).get("status", market.get("status", "unknown")), "market_environment_status": environment.get("status", "unavailable"), "kit_status": kit.get("status", "unavailable"), "historical_proxy_used": any(i.get("historical_proxy", False) for i in items)}}
    report["input_snapshot_hash"] = hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
    root = Path(output_root or os.getenv("STOCKSCOPE_FUSION_REPORT_ROOT", Path(__file__).resolve().parents[2] / "data" / "fusion_reports")); root.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{ticker}|{as_of}".encode()).hexdigest(); (root / f"{key}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"); (root / f"{key}.md").write_text(_markdown(report), encoding="utf-8")
    return report
