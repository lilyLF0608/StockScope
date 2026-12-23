from app.services.fusion_snapshot import build_snapshot
from app.services.stage4c_fusion import _signals
from app.services.stage4d_analysis import prepare_evidence


KIT_DATA = r"D:\KiT\phase4_stage2\data"


def test_historical_kit_is_loaded_into_anchor_snapshot_and_control_signal():
    snapshot = build_snapshot("300750.SZ", "2026-11-20T15:00:00+08:00", data_root=KIT_DATA)
    kit = snapshot["kit_prediction"]
    assert kit["status"] == "historical_replay"
    assert kit["anchor_date"].startswith("2026-11-20")
    assert kit["is_live_forecast"] is False
    assert kit["median_return_20"] == 0.05321010492424261
    signals = _signals(snapshot["text_summary"], snapshot["market_analysis"], kit, snapshot["market_environment"])
    assert signals["control_signal"]["direction"] == "bullish"
    assert signals["decision_fusion"]["components"]
    assert signals["decision_fusion"]["weights"] == {"text": 0.35, "technical": 0.25, "kit": 0.4}
    assert signals["control_signal"]["path_fraction_interpretation"] == "uncalibrated_model_path_fraction"


def test_kit_evidence_keys_are_available_to_final_roles():
    snapshot = build_snapshot("300750.SZ", "2026-11-20T15:00:00+08:00", data_root=KIT_DATA)
    evidence = prepare_evidence(snapshot)
    assert "K1" in evidence and "K2" in evidence
    assert evidence["K1"]["usage_type"] == "historical_replay"
    assert evidence["K2"]["decision_fusion"]["weights"]["kit"] == 0.4
