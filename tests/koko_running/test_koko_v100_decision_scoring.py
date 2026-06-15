from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
DRY_RUN_PATH = PACKAGE_DIR / "koko_v100_value_loop_dry_run.py"
FIXTURE_PATH = PACKAGE_DIR / "fixtures" / "field_mapping_samples.json"
CONTRACT_PATH = PACKAGE_DIR / "field_mapping_contract.md"


def load_dry_run_module():
    spec = importlib.util.spec_from_file_location("koko_v100_value_loop_dry_run", DRY_RUN_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_amazon_base_quality_cannot_queue_when_active_acceptance_scenario_rejects():
    module = load_dry_run_module()
    result = module.run_dry_run()
    amazon = next(item for item in result["decisions"] if item["source_platform"] == "amazon")

    assert amazon["decision"] == "reject"
    assert amazon["collection_eligibility"] == "not_eligible"
    assert amazon["listing_policy"] == "listing_candidate"
    assert amazon["listing_allowed"] is True
    assert amazon["queue_eligible"] is False
    assert amazon["exact_same_product_gate"]["gate_status"] == "pass"
    assert amazon["visual_evidence"]["visual_gate_status"] == "pass"
    assert amazon["acceptance_gate_summary"]["status"] == "reject"
    assert amazon["score"] >= 75
    assert amazon["score_breakdown"]["metrics_source"] == "source_metrics"
    assert amazon["scoring_input_metrics"]["monthly_sales"] == 55650
    assert amazon["scoring_input_metrics"]["potential_index"] == 82.0
    assert result["dianxiaomi_queue"]["queue"] == []
    assert any("Active acceptance scenario did not pass" in item for item in amazon["reasons"])


def test_amazon_can_queue_only_when_base_gates_and_active_acceptance_scenario_pass():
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
    queue = module.build_dianxiaomi_queue([decision], {supplier["offer_id"]: supplier})

    assert decision["exact_same_product_gate"]["gate_status"] == "pass"
    assert decision["visual_evidence"]["visual_gate_status"] == "pass"
    assert decision["acceptance_gate_summary"]["status"] == "pass"
    assert decision["decision"] == "pass"
    assert decision["collection_eligibility"] == "eligible"
    assert decision["queue_eligible"] is True
    assert [item["source_product_id"] for item in queue["queue"]] == [amazon["source_product_id"]]


def test_dry_run_result_declares_active_acceptance_scenarios():
    module = load_dry_run_module()
    result = module.run_dry_run()

    scenarios = result["active_acceptance_scenarios"]
    assert scenarios
    assert scenarios[0]["scenario_id"] == "user_test_20260613_high_threshold_selection"
    assert "seller_count_ge_2" in scenarios[0]["criterion_ids"]


def test_temu_high_quality_trend_metrics_are_reference_only_and_never_queued():
    module = load_dry_run_module()
    result = module.run_dry_run()
    temu = next(item for item in result["decisions"] if item["source_platform"] == "temu")

    assert temu["decision"] == "reference_only"
    assert temu["listing_policy"] == "reference_only"
    assert temu["listing_allowed"] is False
    assert temu["collection_eligibility"] == "not_eligible"
    assert temu["queue_eligible"] is False
    assert temu["score"] >= 70
    assert temu["score_breakdown"]["metrics_source"] == "trend_metrics"
    assert temu["scoring_input_metrics"]["monthly_sales"] == 12728
    assert temu["scoring_input_metrics"]["cumulative_sales"] == 81000
    assert all(item["source_product_id"] != temu["source_product_id"] for item in result["dianxiaomi_queue"]["queue"])


def test_low_quality_or_high_risk_amazon_is_rejected_and_not_queued():
    module = load_dry_run_module()
    fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    low_quality = module.normalize_amazon_source(fixtures["amazon_low_quality_scoring_sample"])
    supplier = module.normalized_field_mapping_records()["supplier_candidate"]
    supplier["offer_id"] = supplier["supplier_candidate_id"]

    decision = module.decide(low_quality, supplier)
    queue = module.build_dianxiaomi_queue([decision], {supplier["offer_id"]: supplier})

    assert decision["decision"] == "reject"
    assert decision["collection_eligibility"] == "not_eligible"
    assert decision["queue_eligible"] is False
    assert "negative_potential_index" in decision["risk_flags"]
    assert decision["score_breakdown"]["metrics_source"] == "source_metrics"
    assert decision["scoring_input_metrics"]["rating"] == 3.2
    assert queue["queue"] == []
    assert "not pass" in queue["rejected"][0]["reason"]


def test_score_breakdown_uses_metric_fields_not_only_policy_mapping():
    module = load_dry_run_module()
    result = module.run_dry_run()
    decisions = {item["source_platform"]: item for item in result["decisions"]}

    amazon_breakdown = decisions["amazon"]["score_breakdown"]
    temu_breakdown = decisions["temu"]["score_breakdown"]
    for field in [
        "monthly_sales",
        "monthly_revenue",
        "rating",
        "review_count",
        "price",
    ]:
        assert field in amazon_breakdown
        assert field in temu_breakdown

    for field in ["fulfillment_method", "fba_fee", "category_fit", "has_aplus", "potential_index"]:
        assert field in amazon_breakdown

    for field in ["monthly_sales_growth", "cumulative_sales", "managed_type", "category_fit"]:
        assert field in temu_breakdown


def test_field_mapping_contract_documents_decision_scoring_inputs_and_gates():
    contract = CONTRACT_PATH.read_text(encoding="utf-8")

    assert "## Decision Scoring Inputs and Gates" in contract
    for field in [
        "`monthly_sales`",
        "`monthly_revenue`",
        "`rating`",
        "`review_count`",
        "`fulfillment_method`",
        "`fba_fee`",
        "`category_major`",
        "`category_leaf`",
        "`price`",
        "`has_aplus`",
        "`potential_index`",
        "`monthly_sales_growth`",
        "`cumulative_sales`",
        "`managed_type`",
        "`bsr_category`",
        "`department`",
    ]:
        assert field in contract

    for field in [
        "`decision`",
        "`score`",
        "`score_breakdown`",
        "`scoring_input_metrics`",
        "`risk_flags`",
        "`reasons`",
        "`operational_judgment`",
        "`queue_eligible`",
    ]:
        assert field in contract

    for gate in [
        "`decision=reference_only`",
        "`listing_policy=reference_only`",
        "`listing_allowed=false`",
        "`collection_eligibility=not_eligible`",
        "`queue_eligible=false`",
        "`exact_same_product_gate=pass`",
        "`dianxiaomi_payload` | pending_mapping",
    ]:
        assert gate in contract
