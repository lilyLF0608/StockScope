from pathlib import Path
from app.services.stage4c_fusion import build_fusion_report
from app.services.intel_store import IntelStore

def test_fusion_real_market_and_missing_kit(tmp_path):
    report = build_fusion_report("300750.SZ", "2026-12-18 15:00:00", data_root=r"D:\KiT\inference_data", output_root=tmp_path)
    assert report["market_analysis"]["market_data"]["rows"] == 718
    assert report["market_analysis"]["kit_prediction"]["status"] == "not_run"
    assert report["llm_report"]["status"] in {"not_configured", "generated", "failed"}
    assert len(list(tmp_path.glob("*.json"))) == 1
    assert len(list(tmp_path.glob("*.md"))) == 1

def test_missing_text_and_market_are_explicit(tmp_path):
    report = build_fusion_report("000002.SZ", "2026-12-18 15:00:00", data_root=tmp_path / "missing", store=IntelStore(tmp_path / "empty.db"), output_root=tmp_path / "out")
    assert report["text_summary"]["status"] == "no_current_text"
    assert report["market_analysis"]["status"] == "unavailable"
    assert report["data_quality"]["kit_status"] == "unavailable"
