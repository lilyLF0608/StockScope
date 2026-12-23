from app.routers import stage4d


def test_cache_read_is_stock_scoped_and_does_not_generate(tmp_path, monkeypatch):
    monkeypatch.setattr(stage4d, "REPORT_ROOT", tmp_path)

    def unexpected(*args, **kwargs):
        raise AssertionError("cache read attempted to build a snapshot or generate")

    monkeypatch.setattr(stage4d, "generate_report", unexpected)
    monkeypatch.setattr(stage4d, "build_snapshot", unexpected)
    monkeypatch.setattr(stage4d, "render_markdown", unexpected)
    path = tmp_path / "FINAL_INTEGRATED_ANALYSIS_300750_SZ.json"
    path.write_text('{"stock_code":"000333.SZ","status":"complete"}', encoding="utf-8")
    assert stage4d.latest_report("300750.SZ") is None
    path.write_text('{"stock_code":"300750.SZ","status":"complete","as_of":"2026-12-21","generated_at":"2026-12-22"}', encoding="utf-8")
    path.with_suffix(".md").write_text("# Cached report", encoding="utf-8")
    report = stage4d.latest_report("300750.SZ")
    assert report["cached"] and report["as_of"] == "2026-12-21"
    assert report["generated_at"] == "2026-12-22"
    assert report["markdown"] == "# Cached report"
    assert stage4d.latest_report("000333.SZ") is None
