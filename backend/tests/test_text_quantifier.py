from app.services.text_quantifier import TextQuantificationCache, aggregate_quantifications, quantify_text


def test_quantify_contains_required_structured_fields(tmp_path):
    item = quantify_text(stock_code="300750.SZ", source="cninfo_announcement", title="公司回购并实现利润增长", content="公司公告称利润增长，拟回购股份。", url="https://example.test/a", published_at="2026-12-20 10:00", fetched_at="2026-12-20T02:00:00+00:00")
    assert item["stock_code"] == "300750.SZ"
    assert item["direction"] == "bullish"
    assert "capital_action" in item["event_categories"]
    assert item["historical_proxy"] is False
    cached = TextQuantificationCache(tmp_path).get_or_compute({"stock_code": "300750", "source": "x", "title": "增长", "content": "利润增长", "url": "u", "published_at": "2026-12-20 10:00", "fetched_at": "f"})
    assert cached["text_hash"]


def test_aggregate_respects_as_of():
    rows = [quantify_text(stock_code="300750", source="x", title="利好", content="增长", url="u", published_at="2026-12-20 10:00", fetched_at="f"), quantify_text(stock_code="300750", source="x", title="风险", content="处罚", url="v", published_at="2026-12-21 10:00", fetched_at="f")]
    result = aggregate_quantifications(rows, "300750.SZ", "2026-12-20 23:59")
    assert result["text_count"] == 1
    assert result["bullish_share"] == 1
