from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
LIVE_PATH = PACKAGE_DIR / "koko_v100_live_value_loop.py"
GATE_PATH = PACKAGE_DIR / "koko_acceptance_gate.py"
SCENARIO_PATH = PACKAGE_DIR / "acceptance_scenarios" / "user_test_20260613_high_threshold_selection.json"


def load_module(path: Path, name: str):
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_compliance_review_status_requires_all_checks_pass():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    source = {"source_product_id": "B0RISK"}
    verdicts = {
        "B0RISK": {
            "source_product_id": "B0RISK",
            "brand_logo": "pass",
            "patent_design": "pass",
            "eu_qualification": "pass",
            "restricted_category": "pass",
        }
    }

    result = module.compliance_review_status(source, verdicts)

    assert result["status"] == "pass"
    assert all(item["status"] == "pass" for item in result["checks"])


def test_compliance_review_status_rejects_any_failed_dimension():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    source = {"source_product_id": "B0RISK"}
    verdicts = {
        "B0RISK": {
            "source_product_id": "B0RISK",
            "brand_logo": "pass",
            "patent_design": "reject",
            "eu_qualification": "pass",
            "restricted_category": "pass",
        }
    }

    result = module.compliance_review_status(source, verdicts)

    assert result["status"] == "reject"
    assert result["reason"] == "manual compliance review rejected at least one risk dimension"


def test_manual_review_acceptance_gate_rejects_explicit_compliance_reject():
    gate = load_module(GATE_PATH, "koko_acceptance_gate")
    scenario = gate.load_acceptance_scenario(SCENARIO_PATH)
    source = {
        "source_product_id": "B0USERTEST001",
        "source_platform": "amazon",
        "title": "Garden hose elbow connector holder",
        "price": 19.99,
        "category": "Garden Hose Parts & Connectors",
        "source_metrics": {
            "monthly_sales": 1200,
            "listed_at": "2026-04-20",
            "variant_count": 2,
            "fulfillment_method": "FBA",
            "seller_count": 3,
            "temu_competition_count": 1,
        },
    }
    supplier = {"supplier_candidate_id": "1688-001", "price": 20}

    result = gate.evaluate_acceptance_gate(
        source=source,
        supplier=supplier,
        decision={"exact_same_product_gate": {"gate_status": "pass"}, "pricing": {"net_margin": 0.5}},
        scenario=scenario,
        context={"visual_ip_logo_patent_review": "reject"},
    )

    risk_gate = result["criteria"]["ip_logo_patent_visual_review"]
    assert risk_gate["status"] == "reject"
    assert risk_gate["reason"] == "manual/visual evidence rejected"
