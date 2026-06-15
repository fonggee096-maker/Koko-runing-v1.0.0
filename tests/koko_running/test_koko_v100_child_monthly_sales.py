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


def test_variation_text_extracts_child_monthly_sales_range():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")

    items = module.extract_variation_items("子体：B082J74NZN，属性：Size=Medium,Color=Black，子体月销量：600-700")

    assert items == [
        {
            "产品ASIN码": "B082J74NZN",
            "raw_variation_text": "子体：B082J74NZN，属性：Size=Medium,Color=Black，子体月销量：600-700",
            "child_monthly_sales_min": 600,
            "child_monthly_sales_max": 700,
            "child_monthly_sales_midpoint": 650,
        }
    ]


def test_user_scenario_uses_child_monthly_sales_not_aggregate_monthly_sales():
    gate = load_module(GATE_PATH, "koko_acceptance_gate")
    scenario = gate.load_acceptance_scenario(SCENARIO_PATH)
    source = {
        "source_product_id": "B0USERTEST001",
        "source_platform": "amazon",
        "title": "Garden hose elbow connector holder",
        "price": 19.99,
        "category": "Garden Hose Parts & Connectors",
        "source_metrics": {
            "monthly_sales": 50000,
            "child_monthly_sales_midpoint": 650,
            "listed_at": "2026-04-20",
            "functional_use_case_status": "pass",
            "variant_count": 2,
            "fulfillment_method": "FBA",
            "seller_count": 3,
            "temu_competition_count": 1,
        },
    }

    result = gate.evaluate_acceptance_gate(
        source=source,
        supplier={"supplier_candidate_id": "1688-001", "price": 20},
        decision={"exact_same_product_gate": {"gate_status": "pass"}, "pricing": {"net_margin": 0.5}},
        scenario=scenario,
        context={"visual_ip_logo_patent_review": "verified"},
    )

    monthly_gate = result["criteria"]["monthly_sales_600_3000"]
    assert monthly_gate["status"] == "pass"
    assert monthly_gate["evidence"]["value"] == 650.0


def test_user_scenario_reviews_missing_child_monthly_sales_even_if_aggregate_exists():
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
            "functional_use_case_status": "pass",
            "variant_count": 2,
            "fulfillment_method": "FBA",
            "seller_count": 3,
            "temu_competition_count": 1,
        },
    }

    result = gate.evaluate_acceptance_gate(
        source=source,
        supplier={"supplier_candidate_id": "1688-001", "price": 20},
        decision={"exact_same_product_gate": {"gate_status": "pass"}, "pricing": {"net_margin": 0.5}},
        scenario=scenario,
        context={"visual_ip_logo_patent_review": "verified"},
    )

    monthly_gate = result["criteria"]["monthly_sales_600_3000"]
    assert monthly_gate["status"] == "review"
    assert monthly_gate["reason"] == "required numeric evidence is missing"
