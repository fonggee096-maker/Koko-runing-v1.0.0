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


def test_fulfillment_profile_normalizes_fba_fbm_values():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    source = {"source_metrics": {"fulfillment_method": "AMZFBA / FBM"}}

    module.apply_fulfillment_profile(source)

    metrics = source["source_metrics"]
    assert metrics["fulfillment_method_raw"] == "AMZFBA / FBM"
    assert metrics["fulfillment_method_normalized"] == "FBA+FBM"
    assert metrics["fulfillment_allowed_methods"] == ["FBA", "FBM"]
    assert metrics["fulfillment_gate_status"] == "pass"


def test_fulfillment_profile_rejects_unknown_delivery_mode():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    source = {"source_metrics": {"fulfillment_method": "Seller Prime local pickup"}}

    module.apply_fulfillment_profile(source)

    metrics = source["source_metrics"]
    assert metrics["fulfillment_method_normalized"] == "Seller Prime local pickup"
    assert metrics["fulfillment_allowed_methods"] == []
    assert metrics["fulfillment_gate_status"] == "reject"


def test_acceptance_gate_reads_normalized_fulfillment_method():
    gate = load_module(GATE_PATH, "koko_acceptance_gate")
    scenario = gate.load_acceptance_scenario(SCENARIO_PATH)
    source = {
        "source_product_id": "B0USERTEST001",
        "source_platform": "amazon",
        "title": "Garden hose elbow connector holder",
        "price": 19.99,
        "category": "Garden Hose Parts & Connectors",
        "source_metrics": {
            "child_monthly_sales_midpoint": 1200,
            "days_since_listing": 55,
            "functional_use_case_status": "pass",
            "variant_count": 2,
            "fulfillment_method": "raw value not used first",
            "fulfillment_method_normalized": "FBA+FBM",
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

    fulfillment_gate = result["criteria"]["fulfillment_fba_fbm_only"]
    assert fulfillment_gate["status"] == "pass"
    assert fulfillment_gate["evidence"]["value"] == "FBA+FBM"
