from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
DRY_RUN_PATH = PACKAGE_DIR / "koko_v100_value_loop_dry_run.py"
FIXTURE_PATH = PACKAGE_DIR / "fixtures" / "field_mapping_samples.json"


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


def supplier(module, samples: dict, key: str) -> dict:
    item = module.normalize_1688_supplier_candidate(samples[key])
    item["offer_id"] = item["supplier_candidate_id"]
    item["identity_fingerprint"] = samples[key]["identity_fingerprint"]
    return item


def test_exact_same_product_positive_fixture_still_needs_acceptance_scenario_to_queue():
    module = load_dry_run_module()
    result = module.run_dry_run()
    decision = next(item for item in result["decisions"] if item["source_product_id"] == "amazon-run-v100-001")

    assert decision["exact_same_product_gate"]["gate_status"] == "pass"
    assert decision["exact_same_product_gate"]["status"] == "pass"
    assert decision["exact_same_product_gate"]["exact_match"] is True
    assert decision["exact_same_product_gate"]["decision_effect"] == "pass_allowed"
    assert decision["acceptance_gate_summary"]["status"] == "reject"
    assert decision["decision"] == "reject"
    assert decision["queue_eligible"] is False
    assert result["dianxiaomi_queue"]["queue"] == []


def test_exact_same_product_negative_fixtures_cannot_pass_or_queue():
    module = load_dry_run_module()
    samples = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    amazon = module.apply_listing_policy(module.normalized_field_mapping_records()["amazon_source"])
    negative_keys = [
        "exact_gate_negative_pack_count",
        "exact_gate_negative_structure_accessory",
        "exact_gate_negative_b0btj68lsc_same_use_case",
    ]
    decisions = [module.decide(amazon, supplier(module, samples, key)) for key in negative_keys]
    queue = module.build_dianxiaomi_queue(
        decisions,
        {decision["supplier_candidate_id"]: {} for decision in decisions},
    )

    assert queue["queue"] == []
    for decision in decisions:
        gate = decision["exact_same_product_gate"]
        assert gate["gate_status"] in {"review", "reject"}
        assert gate["exact_match"] is False
        assert gate["decision_effect"] in {"review_required", "reject_required"}
        assert gate["identity_checks"]
        assert gate["mismatch_reasons"]
        assert decision["decision"] in {"review", "reject"}
        assert decision["queue_eligible"] is False


def test_b0btj68lsc_same_use_case_fixture_is_rejected_not_promoted():
    module = load_dry_run_module()
    samples = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    amazon = module.apply_listing_policy(module.normalized_field_mapping_records()["amazon_source"])
    candidate = supplier(module, samples, "exact_gate_negative_b0btj68lsc_same_use_case")

    decision = module.decide(amazon, candidate)

    assert candidate["product_url"] == "https://detail.1688.com/offer/673765443659.html"
    assert decision["exact_same_product_gate"]["gate_status"] == "reject"
    assert decision["decision"] == "reject"
    assert decision["queue_eligible"] is False
    assert any("phone-window/layout/geometry conflict" in item for item in decision["exact_same_product_gate"]["mismatch_reasons"])


def test_temu_remains_reference_only_and_exact_gate_cannot_queue_it():
    module = load_dry_run_module()
    result = module.run_dry_run()
    temu = next(item for item in result["decisions"] if item["source_platform"] == "temu")

    assert temu["decision"] == "reference_only"
    assert temu["exact_same_product_gate"]["gate_status"] == "not_applicable"
    assert temu["exact_same_product_gate"]["decision_effect"] == "reference_only"
    assert temu["queue_eligible"] is False
    assert all(item["source_product_id"] != temu["source_product_id"] for item in result["dianxiaomi_queue"]["queue"])
