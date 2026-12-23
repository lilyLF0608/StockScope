import io
import json
from urllib.error import HTTPError

import pytest

from app.services import llm_client
from app.services.fusion_snapshot import beijing_time, select_text
from app.services.stage4c_fusion import _signals
from app.services.stage4d_analysis import generate_report, snapshot_hash, validate_persona


def test_offset_cutoff_filters_fetch_time_and_publication():
    cutoff = beijing_time("2026-12-18T15:00:00+08:00")
    base = {"stock_code": "300750", "source": "eastmoney_news", "title": "公司公告", "raw_content": "摘录",
            "clean_content": "摘录", "published_at": "2026-12-18 14:00", "fetched_at": "2026-12-18T07:00:00Z"}
    rows = [
        dict(base, id=1, url="https://example.test/1"),
        dict(base, id=2, url="https://example.test/2", fetched_at="2026-12-18T07:00:00.000001Z"),
        dict(base, id=3, url="https://example.test/3", published_at="2026-12-18T07:01:00Z"),
    ]
    items, exclusions = select_text(rows, "300750.SZ", cutoff)
    assert [item["evidence_id"] for item in items] == ["T1"]
    assert items[0]["fetched_at"] == cutoff.isoformat()
    assert exclusions == {"after_cutoff": 2}


def test_unavailable_is_not_zero_or_a_forecast():
    result = _signals({"sentiment_mean": None}, {}, {"status": "not_run"})
    assert result["text_sentiment"]["value"] is None
    assert result["technical"]["direction"] == "unavailable"
    assert result["kit"] == {"status": "not_run", "artifact_status": "not_run", "is_forecast": False}
    assert result["consistency"] == "uncertain"


def test_market_environment_is_context_only_and_requires_real_index_returns():
    result = _signals(
        {"sentiment_mean": 0.2},
        {"market_data": {"latest_close": 12.0}, "technical_indicators": {"ma20": 10.0}},
        {"status": "not_run"},
        {"indexes": [
            {"symbol": "SH000001", "status": "available", "return_pct": 0.5},
            {"symbol": "SZ399001", "status": "unavailable", "return_pct": None},
        ]},
    )
    assert result["market_environment"] == {
        "direction": "bullish", "mean_index_return_pct": 0.5,
        "available_index_count": 1, "reference_only": True,
        "causal_relationship_established": False,
    }
    unavailable = _signals({"sentiment_mean": None}, {}, {"status": "not_run"}, {"indexes": []})
    assert unavailable["market_environment"]["direction"] == "unavailable"
    assert unavailable["market_environment"]["mean_index_return_pct"] is None


@pytest.mark.parametrize(("failure", "expected"), [
    (TimeoutError("private detail"), "timeout"),
    (HTTPError("https://example.test", 503, "private detail", {}, None), "http_503"),
    (b'{"choices":[{"message":{"content":"not JSON"}}]}', "invalid_endpoint_or_response"),
])
def test_http_errors_are_sanitized(monkeypatch, failure, expected):
    monkeypatch.setenv("STOCKSCOPE_LLM_ENDPOINT", "https://example.test")
    monkeypatch.setenv("STOCKSCOPE_LLM_API_KEY", "test-sentinel")
    monkeypatch.setenv("STOCKSCOPE_LLM_MODEL", "test-model")

    class Opener:
        def open(self, request, timeout):
            if isinstance(failure, Exception):
                raise failure
            return io.BytesIO(failure)

    monkeypatch.setattr(llm_client, "build_opener", lambda *_: Opener())
    with pytest.raises(llm_client.LLMRequestError) as caught:
        llm_client.request_json([], timeout=1)
    assert str(caught.value) == expected


def test_role_rejects_fabricated_reference():
    entry = {"text": "Example", "refs": ["T123"]}
    with pytest.raises(llm_client.LLMRequestError, match="invalid_evidence_reference"):
        validate_persona({"claims": [entry], "risks": [entry], "outlook": "分歧"}, {"M1"})


def test_missing_evidence_saves_only_partial(tmp_path):
    snapshot = {"stock_code": "300750.SZ", "as_of": "2026-12-18T15:00:00+08:00", "text_items": [],
                "text_summary": {"text_count": 0, "sentiment_mean": None}, "market_analysis": {},
                "kit_prediction": {"status": "not_run"}, "text_quality": {"sources": {}}}
    report, cached = generate_report(snapshot, tmp_path)
    assert not cached and report["status"] == "partial"
    assert all(row["status"] == "blocked" for row in report["roles"].values())
    assert report["input_snapshot_hash"] == snapshot_hash(report["input_snapshot"])
    assert json.loads((tmp_path / "STAGE4D_PARTIAL_300750_SZ.json").read_text(encoding="utf-8")) == report
