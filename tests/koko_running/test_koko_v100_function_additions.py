from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
DRY_RUN_PATH = PACKAGE_DIR / "koko_v100_value_loop_dry_run.py"


def load_dry_run_module():
    spec = importlib.util.spec_from_file_location("koko_v100_value_loop_dry_run", DRY_RUN_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def temu_product(days: int, weekly: int, total: int, **flags):
    qualification_flags = {
        "has_electrical_or_battery_risk": False,
        "has_maternal_baby_risk": False,
        "has_size_complexity_apparel_return_risk": False,
        "is_functional_use_case_product": True,
        "is_pure_aesthetic_product": False,
    }
    qualification_flags.update(flags)
    return {
        "source_product_id": "temu-fixture",
        "source_platform": "temu",
        "title": "Reflective running pouch",
        "days_since_listing": days,
        "shop_type": "full_managed",
        "weekly_sales": weekly,
        "total_sales": total,
        "qualification_flags": qualification_flags,
    }


def test_required_function_addition_contracts_are_valid_json():
    for name in ["risk_exclusion_keywords.json", "temu_filter_rules.json", "pricing_rules.json"]:
        data = json.loads((PACKAGE_DIR / name).read_text(encoding="utf-8"))
        assert data["schema_version"].startswith("koko_running.v1_0_0")


def test_hard_compliance_titles_hit_risk_exclusions():
    module = load_dry_run_module()
    samples = {
        "FCC wireless remote control": "us_fcc_electronics_wireless",
        "Rechargeable battery running lamp": "implied_regulated_product_features",
        "Baby safe stroller cup holder": "children_safety",
        "Medical device pain relief wrap": "medical_health",
    }
    for title, expected_category in samples.items():
        scan = module.scan_title_risk(title)
        assert scan["risk_level"] == "high"
        assert scan["can_auto_pass"] is False
        assert any(match["category"] == expected_category for match in scan["matched"])


def test_contextual_functional_titles_do_not_become_hard_risk_blocks():
    module = load_dry_run_module()
    samples = [
        "Under sink kitchen bathroom organizer shelf",
        "Car seat gap filler storage organizer",
        "Garden hose adapter connector repair kit",
        "Kitchenware food storage container",
    ]
    for title in samples:
        scan = module.scan_title_risk(title)
        assert scan["risk_level"] == "none"
        assert scan["matched"] == []
        assert scan["contextual_matches"]
        assert scan["can_auto_pass"] is True


def test_high_risk_keyword_match_cannot_pass():
    module = load_dry_run_module()
    supplier = module.fixture_data()["mcp_recall"]["result"]["candidates"][0]
    source = module.apply_listing_policy(
        {
            **module.fixture_data()["amazon_candidate"],
            "source_product_id": "amazon-risky",
            "title": "Reflective running belt with battery LED phone holder",
        }
    )
    decision = module.decide(source, supplier)
    assert decision["risk_scan"]["matched"]
    assert decision["decision"] != "pass"
    assert decision["collection_eligibility"] == "needs_review"


def test_temu_four_segment_rules_hit_and_miss():
    module = load_dry_run_module()
    cases = [
        (temu_product(30, 15, 0), "logic_1_new_1m"),
        (temu_product(45, 25, 0), "logic_2_new_2m"),
        (temu_product(75, 35, 0), "logic_3_new_3m"),
        (temu_product(120, 35, 0), "logic_4_mature_controlled_weekly_sales"),
    ]
    for product, rule_id in cases:
        result = module.evaluate_temu_filter(product)
        assert result["passed_filter"] is True
        assert rule_id in result["matched_rules"]

    miss = module.evaluate_temu_filter(temu_product(120, 150, 0))
    assert miss["passed_filter"] is False
    assert miss["matched_rules"] == []

    risk_fail = module.evaluate_temu_filter(temu_product(20, 20, 20, has_maternal_baby_risk=True))
    assert risk_fail["passed_filter"] is False
    assert risk_fail["common_failures"]


def test_temu_even_when_filtered_is_reference_only_and_not_queued():
    module = load_dry_run_module()
    product = temu_product(20, 20, 20)
    filter_result = module.evaluate_temu_filter(product)
    assert filter_result["passed_filter"] is True
    assert filter_result["listing_policy"] == "reference_only"
    assert filter_result["collection_eligibility"] == "not_eligible"

    supplier = module.fixture_data()["mcp_recall"]["result"]["candidates"][0]
    decision = module.decide(product, supplier)
    queue = module.build_dianxiaomi_queue([decision], {supplier["offer_id"]: supplier})
    assert queue["queue"] == []
    assert "Only Amazon" in queue["rejected"][0]["reason"]


def test_temu_aliprice_reverse_lookup_collects_amazon_not_temu():
    module = load_dry_run_module()
    fixtures = module.fixture_data()
    result = module.reverse_lookup_temu_to_amazon(fixtures["temu_reference"], fixtures["aliprice_reverse_lookup"])
    assert result["status"] == "matched"
    assert result["source_platform"] == "temu"
    assert result["listing_policy"] == "reference_only"
    assert result["collection_target_platform"] == "amazon"
    assert result["amazon_candidate_id"] == fixtures["amazon_candidate"]["source_product_id"]

    blocked = module.reverse_lookup_temu_to_amazon(fixtures["temu_reference"], {})
    assert blocked["status"] == "blocked"
    assert blocked["amazon_candidate_id"] == ""


def test_1688_price_20_suggests_50_to_60():
    module = load_dry_run_module()
    pricing = module.calculate_pricing(20)
    assert pricing["price_multiplier_range"] == [2.5, 3.0]
    assert pricing["suggested_price_min"] == 50
    assert pricing["suggested_price_max"] == 60


def test_amazon_pass_eligible_pricing_and_exact_gate_required_for_queue():
    module = load_dry_run_module()
    records = module.normalized_field_mapping_records()
    amazon = module.apply_listing_policy(records["amazon_source"])
    amazon["title"] = "Reflective running phone holder organizer"
    amazon["source_metrics"].update(
        {
            "monthly_sales": 1200,
            "monthly_revenue": 29988,
            "child_monthly_sales_midpoint": 1200,
            "listed_at": "2026-04-20",
            "days_since_listing": 55,
            "variant_count": 2,
            "seller_count": 3,
            "same_product_seller_count_evidence_quality": "direct",
            "temu_competition_count": 1,
            "temu_competition_count_evidence_quality": "direct",
            "functional_use_case_status": "pass",
            "fulfillment_method": "FBA",
            "fulfillment_method_normalized": "FBA",
        }
    )
    supplier = records["supplier_candidate"]
    supplier["offer_id"] = supplier["supplier_candidate_id"]

    decision = module.decide(amazon, supplier)
    queue = module.build_dianxiaomi_queue([decision], {supplier["offer_id"]: supplier})["queue"]
    assert len(queue) == 1
    queued = queue[0]
    assert queued["source_platform"] == "amazon"
    assert queued["pricing"]["supplier_price"] == 20
    assert queued["pricing"]["suggested_price_min"] == 50
    assert queued["pricing"]["suggested_price_max"] == 60

    assert decision["decision"] == "pass"
    assert decision["collection_eligibility"] == "eligible"
    assert decision["exact_same_product_gate"]["status"] == "pass"
    assert decision["pricing"]
