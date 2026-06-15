from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
GATE_PATH = PACKAGE_DIR / "koko_acceptance_gate.py"
SCENARIO_PATH = PACKAGE_DIR / "acceptance_scenarios" / "user_test_20260613_high_threshold_selection.json"


def load_gate_module():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_acceptance_gate", GATE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def user_test_source(**overrides):
    source = {
        "source_product_id": "B0USERTEST001",
        "source_platform": "amazon",
        "title": "Garden hose elbow connector holder",
        "price": 19.99,
        "category": "Garden Hose Parts & Connectors",
        "source_metrics": {
            "monthly_sales": 1200,
            "child_monthly_sales_midpoint": 1200,
            "listed_at": "2026-04-20",
            "variant_count": 2,
            "fulfillment_method": "FBA",
            "seller_count": 3,
            "temu_competition_count": 1,
            "functional_use_case_status": "pass",
        },
    }
    source.update(overrides)
    return source


def supplier():
    return {
        "supplier_candidate_id": "1688-001",
        "offer_id": "1688-001",
        "title": "Garden hose elbow connector holder",
        "price": 20,
        "image_url": "https://example.invalid/1688.jpg",
        "product_url": "https://detail.1688.com/offer/1688001.html",
    }


def test_user_test_20260613_is_a_preset_not_the_only_gate_logic():
    module = load_gate_module()
    result = module.evaluate_acceptance_gate(
        source=user_test_source(),
        supplier=supplier(),
        decision={
            "exact_same_product_gate": {"gate_status": "pass"},
            "pricing": {"supplier_price": 20},
        },
        scenario=module.USER_TEST_20260613_SCENARIO,
        context={"visual_ip_logo_patent_review": "verified"},
    )
    assert result["scenario_id"] == "user_test_20260613_high_threshold_selection"
    assert result["status"] == "pass"
    assert result["criteria"]["monthly_sales_600_3000"]["status"] == "pass"
    assert result["criteria"]["1688_exact_same_supplier"]["status"] == "pass"


def test_user_test_preset_reviews_missing_seller_count_instead_of_fake_passing():
    module = load_gate_module()
    source = user_test_source()
    del source["source_metrics"]["seller_count"]
    result = module.evaluate_acceptance_gate(
        source=source,
        supplier=supplier(),
        decision={"exact_same_product_gate": {"gate_status": "pass"}, "pricing": {"supplier_price": 20}},
        scenario=module.USER_TEST_20260613_SCENARIO,
        context={"visual_ip_logo_patent_review": "verified"},
    )
    assert result["status"] == "review"
    assert result["criteria"]["seller_count_ge_2"]["status"] == "review"


def test_custom_acceptance_scenario_can_use_different_fields_and_thresholds():
    module = load_gate_module()
    scenario = {
        "scenario_id": "custom_low_price_fast_turnover",
        "criteria": [
            {
                "id": "monthly_sales_ge_100",
                "type": "number_range",
                "paths": ["source.source_metrics.monthly_sales"],
                "min": 100,
            },
            {
                "id": "price_5_15",
                "type": "number_range",
                "paths": ["source.price"],
                "min": 5,
                "max": 15,
            },
            {
                "id": "supplier_present",
                "type": "supplier_present",
            },
        ],
    }
    result = module.evaluate_acceptance_gate(
        source=user_test_source(price=9.99),
        supplier=supplier(),
        decision={},
        scenario=scenario,
    )
    assert result["scenario_id"] == "custom_low_price_fast_turnover"
    assert result["status"] == "pass"
    assert set(result["criteria"]) == {"monthly_sales_ge_100", "price_5_15", "supplier_present"}


def test_acceptance_scenario_can_load_from_json_config():
    module = load_gate_module()
    scenario = module.load_acceptance_scenario(SCENARIO_PATH)
    result = module.evaluate_acceptance_gate(
        source=user_test_source(),
        supplier=supplier(),
        decision={
            "exact_same_product_gate": {"gate_status": "pass"},
            "pricing": {"supplier_price": 20},
        },
        scenario=scenario,
        context={"visual_ip_logo_patent_review": "verified"},
    )
    assert scenario["scenario_id"] == module.USER_TEST_20260613_SCENARIO["scenario_id"]
    assert [item["id"] for item in scenario["criteria"]] == [
        item["id"] for item in module.USER_TEST_20260613_SCENARIO["criteria"]
    ]
    assert result["status"] == "pass"


def test_acceptance_scenario_validation_rejects_duplicate_criteria():
    module = load_gate_module()
    scenario = {
        "scenario_id": "bad_duplicate_criteria",
        "criteria": [
            {"id": "same_id", "type": "supplier_present"},
            {"id": "same_id", "type": "supplier_present"},
        ],
    }
    try:
        module.validate_acceptance_scenario(scenario)
    except ValueError as exc:
        assert "duplicate acceptance criterion id" in str(exc)
    else:
        raise AssertionError("duplicate criteria should be rejected")


def test_estimated_same_product_seller_count_is_review_not_missing_or_verified_pass():
    module = load_gate_module()
    source = user_test_source()
    del source["source_metrics"]["seller_count"]
    source["source_metrics"]["same_product_seller_count_estimated"] = 4
    source["source_metrics"]["same_product_seller_count_evidence_quality"] = "estimated"
    result = module.evaluate_acceptance_gate(
        source=source,
        supplier=supplier(),
        decision={"exact_same_product_gate": {"gate_status": "pass"}, "pricing": {"supplier_price": 20}},
        scenario=module.load_acceptance_scenario(SCENARIO_PATH),
        context={"visual_ip_logo_patent_review": "verified"},
    )
    seller_gate = result["criteria"]["seller_count_ge_2"]
    assert seller_gate["status"] == "review"
    assert seller_gate["reason"] == "estimated numeric evidence is inside required range; manual verification required"
    assert seller_gate["evidence"]["value"] == 4.0
    assert seller_gate["evidence"]["evidence_quality"] == "estimated"


def test_estimated_temu_competition_count_is_review_not_verified_pass():
    module = load_gate_module()
    source = user_test_source()
    del source["source_metrics"]["temu_competition_count"]
    source["source_metrics"]["temu_competition_count_estimated"] = 1
    source["source_metrics"]["temu_competition_count_evidence_quality"] = "estimated"
    result = module.evaluate_acceptance_gate(
        source=source,
        supplier=supplier(),
        decision={"exact_same_product_gate": {"gate_status": "pass"}, "pricing": {"supplier_price": 20}},
        scenario=module.load_acceptance_scenario(SCENARIO_PATH),
        context={"visual_ip_logo_patent_review": "verified"},
    )
    temu_gate = result["criteria"]["temu_competition_0_2"]
    assert temu_gate["status"] == "review"
    assert temu_gate["reason"] == "estimated numeric evidence is inside required range; manual verification required"
    assert temu_gate["evidence"]["value"] == 1.0
    assert temu_gate["evidence"]["evidence_quality"] == "estimated"


def test_profit_opportunity_prefers_net_margin_over_purchase_price_gap():
    module = load_gate_module()
    result = module.evaluate_acceptance_gate(
        source=user_test_source(price=19.99),
        supplier=supplier(),
        decision={
            "exact_same_product_gate": {"gate_status": "pass"},
            "pricing": {
                "supplier_price": 20,
                "net_margin": 0.12,
                "rough_purchase_price_margin": 0.86,
            },
        },
        scenario=module.load_acceptance_scenario(SCENARIO_PATH),
        context={"visual_ip_logo_patent_review": "verified"},
    )
    profit_gate = result["criteria"]["profit_opportunity"]
    assert profit_gate["status"] == "reject"
    assert profit_gate["reason"] == "net margin is below threshold"
    assert profit_gate["evidence"]["margin"] == 0.12
