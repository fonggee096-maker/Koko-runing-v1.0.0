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


def test_pending_manual_1688_image_review_does_not_override_gate():
    module = load_live_module()
    gate = {"status": "review", "gate_status": "review", "exact_match": False, "confidence": 0.25}
    source = {"source_product_id": "B0TEST"}
    supplier = {"supplier_candidate_id": "1688TEST"}

    updated = module.apply_manual_1688_image_review(
        gate,
        source,
        supplier,
        {
            "B0TEST::1688TEST": {
                "source_product_id": "B0TEST",
                "supplier_candidate_id": "1688TEST",
                "verdict": "pending",
            }
        },
    )

    assert updated["gate_status"] == "review"
    assert updated["exact_match"] is False
    assert updated["manual_image_review"]["status"] == "pending"


def test_pass_manual_1688_image_review_overrides_only_matching_pair():
    module = load_live_module()
    gate = {
        "status": "review",
        "gate_status": "review",
        "exact_match": False,
        "confidence": 0.25,
        "mismatch_reasons": ["title-derived identity evidence is incomplete"],
    }
    source = {"source_product_id": "B0TEST"}
    supplier = {"supplier_candidate_id": "1688TEST"}
    verdicts = {
        "B0TEST::1688OTHER": {
            "source_product_id": "B0TEST",
            "supplier_candidate_id": "1688OTHER",
            "verdict": "pass",
        },
        "B0TEST::1688TEST": {
            "source_product_id": "B0TEST",
            "supplier_candidate_id": "1688TEST",
            "verdict": "pass",
            "evidence_path": "out/live_contact_sheets/B0TEST_1688TEST.html",
        },
    }

    updated = module.apply_manual_1688_image_review(gate, source, supplier, verdicts)

    assert updated["gate_status"] == "pass"
    assert updated["status"] == "pass"
    assert updated["exact_match"] is True
    assert updated["confidence"] == 0.95
    assert updated["manual_image_review"]["evidence_path"] == "out/live_contact_sheets/B0TEST_1688TEST.html"


def test_manual_review_can_promote_soft_evidence_flags_to_pass():
    module = load_live_module()
    decision = {
        "source_platform": "amazon",
        "listing_allowed": True,
        "collection_eligibility": "needs_review",
        "risk_scan": {"matched": [], "contextual_matches": []},
        "score": 82,
        "score_breakdown": {"metrics_source": "source_metrics"},
        "risk_flags": ["missing_aplus", "category_fit_unclear"],
        "exact_same_product_gate": {
            "gate_status": "pass",
            "manual_image_review": {"status": "pass"},
            "reasons": [],
        },
        "visual_evidence": {
            "visual_gate_status": "pass",
            "visual_mismatch_reasons": [],
        },
        "pricing": {
            "supplier_price": 5.5,
            "net_margin": 0.38,
        },
        "acceptance_gate_summary": {
            "status": "pass",
            "reasons": [],
        },
        "reasons": ["soft evidence flags require prior manual review"],
    }

    updated = module.apply_decision_outcome_from_gates(decision)

    assert updated["decision"] == "pass"
    assert updated["collection_eligibility"] == "eligible"
    assert updated["queue_eligible"] is True
    assert updated["next_action"] == "dianxiaomi_safe_handoff"


def test_manual_review_still_blocks_hard_risk_flags():
    module = load_live_module()
    decision = {
        "source_platform": "amazon",
        "listing_allowed": True,
        "risk_scan": {"matched": [], "contextual_matches": []},
        "score": 82,
        "score_breakdown": {"metrics_source": "source_metrics"},
        "risk_flags": ["low_rating"],
        "exact_same_product_gate": {
            "gate_status": "pass",
            "manual_image_review": {"status": "pass"},
            "reasons": [],
        },
        "visual_evidence": {"visual_gate_status": "pass", "visual_mismatch_reasons": []},
        "pricing": {"supplier_price": 5.5, "net_margin": 0.38},
        "acceptance_gate_summary": {"status": "pass", "reasons": []},
        "reasons": ["rating risk remains blocking"],
    }

    updated = module.apply_decision_outcome_from_gates(decision)

    assert updated["decision"] == "review_to_user_confirm"
    assert updated["collection_eligibility"] == "needs_review"
    assert updated["queue_eligible"] is False
