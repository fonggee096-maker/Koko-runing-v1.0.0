from __future__ import annotations

import importlib.util
import sys
from datetime import date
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


def test_listing_age_profile_writes_days_since_listing_and_reference_date():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    source = {"source_metrics": {"listed_at": "2026-04-20"}}

    module.apply_listing_age_profile(source, today=date(2026, 6, 14))

    metrics = source["source_metrics"]
    assert metrics["listed_at"] == "2026-04-20"
    assert metrics["days_since_listing"] == 55
    assert metrics["listing_age_evidence_quality"] == "verified"
    assert metrics["listing_age_reference_date"] == "2026-06-14"


def test_listing_age_profile_marks_missing_when_date_unparseable():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    source = {"source_metrics": {"listed_at": "unknown"}}

    module.apply_listing_age_profile(source, today=date(2026, 6, 14))

    metrics = source["source_metrics"]
    assert metrics["days_since_listing"] is None
    assert metrics["listing_age_evidence_quality"] == "missing"
    assert metrics["listing_age_method"] == "listed_at_missing_or_unparseable"


def test_user_scenario_reads_precomputed_days_since_listing():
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
            "listed_at": "2020-01-01",
            "days_since_listing": 55,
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

    age_gate = result["criteria"]["listed_within_90_days"]
    assert age_gate["status"] == "pass"
    assert age_gate["evidence"]["days_since_listing"] == 55.0
