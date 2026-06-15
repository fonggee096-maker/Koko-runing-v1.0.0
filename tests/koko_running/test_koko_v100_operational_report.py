from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
LIVE_PATH = PACKAGE_DIR / "koko_v100_live_value_loop.py"


def load_live_module():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_v100_live_value_loop", LIVE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_operational_decision_report_groups_business_outcomes():
    module = load_live_module()
    result = {
        "status": "partial",
        "source_task": {
            "category": "kitchen storage",
            "selected_parameter_model": {
                "model_id": "high_growth",
                "model_name": "高增长模型",
                "migration_status": "confirmed",
                "unsupported_filter_count": 10,
            },
        },
        "dianxiaomi_handoff": {"status": "waiting_user_confirmation"},
        "manual_review_worklist": {"task_count": 2, "action_type_counts": {"1688_image_same_product_review": 1}},
        "sources": [
            {"source_product_id": "B0PASS", "title": "Sink caddy", "price": 19.99},
            {"source_product_id": "T0REF", "title": "Temu trend reference", "price": 8.99},
        ],
        "supplier_candidates": [
            {"supplier_candidate_id": "1688PASS", "price": 20},
        ],
        "decisions": [
            {
                "source_product_id": "B0PASS",
                "source_platform": "amazon",
                "supplier_candidate_id": "1688PASS",
                "decision": "pass",
                "operational_judgment": "推荐采集",
                "next_action": "dianxiaomi_safe_handoff",
                "pricing": {"net_profit_usd": 5.2, "net_margin": 0.26, "amazon_price_usd": 19.99, "supplier_price_cny": 20},
                "exact_same_product_gate": {"gate_status": "pass"},
                "visual_evidence": {"contact_sheet_path": "out/live_contact_sheets/B0PASS_1688PASS.html"},
                "compliance_review": {"status": "pass"},
                "acceptance_gate_summary": {"status": "pass"},
                "reasons": ["all gates passed"],
            },
            {
                "source_product_id": "T0REF",
                "source_platform": "temu",
                "decision": "reference_only",
                "operational_judgment": "仅供参考",
                "next_action": "trend_reference_only",
                "listing_policy": "reference_only",
                "queue_eligible": False,
                "exact_same_product_gate": {},
                "visual_evidence": {},
                "acceptance_gate_summary": {},
                "reasons": ["Temu cannot enter collection"],
            },
        ],
    }

    report = module.render_operational_decision_report(result)

    assert "# Koko Running 运营决策报告" in report
    assert "## 推荐采集" in report
    assert "## 人工复核" in report
    assert "## 放弃" in report
    assert "## Temu 趋势参考" in report
    assert "`high_growth` / 高增长模型" in report
    assert "净利 `$5.2`" in report
    assert "只有 `decision=pass`" in report
    assert "Temu 来源只做趋势参考" in report


def test_operational_report_formats_negative_profit_as_negative_money():
    module = load_live_module()

    assert module.compact_money(-1.87, "$") == "-$1.87"
