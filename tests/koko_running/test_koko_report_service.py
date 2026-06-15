from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
SERVICE_PATH = PACKAGE_DIR / "koko_report_service.py"


def load_report_service():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_report_service", SERVICE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def minimal_result() -> dict:
    return {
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
        "dianxiaomi_handoff": {"status": "blocked"},
        "manual_review_worklist": {"task_count": 2, "action_type_counts": {"1688_image_same_product_review": 1}},
        "sources": [
            {"source_product_id": "B0PASS", "title": "Sink caddy", "price": 19.99},
            {"source_product_id": "T0REF", "title": "Temu trend reference", "price": 8.99},
        ],
        "supplier_candidates": [{"supplier_candidate_id": "1688PASS", "price": 20}],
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
                "reasons": ["High-risk exclusion keyword matched; product cannot auto-pass."],
            },
        ],
        "live_collection_result": "blocked",
        "live_network_called": True,
        "live_business_actions_executed": False,
        "active_acceptance_scenarios": [{"scenario_id": "test", "criterion_count": 1}],
        "amazon_sample_count": 1,
        "sample_limit": 1,
        "sorftime_amazon_call": {"status": "ok", "attempted": True, "tool": "product_search", "call_count": 1, "sample_count": 1},
        "temu_call": {"status": "ok", "attempted": True, "tool": "temu_product_search", "call_count": 1, "sample_count": 1},
        "supplier_recall_call": {"status": "ok", "attempted": True, "tool": "1688_image_search", "call_count": 1, "sample_count": 1, "candidate_count": 1},
        "per_sample_evidence": [],
        "task_level_acceptance": {},
        "acceptance_field_matrix": [],
        "blockers": ["manual review required"],
        "user_action_required": ["review evidence"],
    }


def test_report_service_renders_operational_report_without_live_module():
    service = load_report_service()
    report = service.render_operational_decision_report(minimal_result())

    assert "# Koko Running 运营决策报告" in report
    assert "`high_growth` / 高增长模型" in report
    assert "净利 `$5.2`" in report
    assert "Temu 来源只做趋势参考" in report
    assert "当前状态：部分完成" in report
    assert "店小秘状态：已阻断" in report
    assert "命中高风险排除词" in report
    assert "Decision:" not in report


def test_report_service_live_index_keeps_manual_worklist_path_configurable():
    service = load_report_service()
    index = service.live_index(minimal_result(), manual_review_worklist_path="out/custom_manual_review_worklist.json")

    assert index["manual_review_worklist"] == "out/custom_manual_review_worklist.json"
    assert index["acceptance_boundary"]["temu_reference_only"] is True
    assert index["acceptance_boundary"]["no_publish"] is True
