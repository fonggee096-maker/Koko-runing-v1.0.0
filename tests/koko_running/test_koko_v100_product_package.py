from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
CONTRACT_PATH = PACKAGE_DIR / "koko_v100_product_contract.json"
DRY_RUN_PATH = PACKAGE_DIR / "koko_v100_value_loop_dry_run.py"
REPORT_PATH = PACKAGE_DIR / "out" / "koko_v100_value_loop_report.md"


def load_dry_run_module():
    spec = importlib.util.spec_from_file_location("koko_v100_value_loop_dry_run", DRY_RUN_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_json_contract_layers_exist():
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert set(contract["layers"]) == {"soul", "virtualized_skill", "mcp"}
    assert contract["listing_policy"]["amazon"]["source_role"] == "listing_candidate"
    assert contract["listing_policy"]["temu"]["listing_policy"] == "reference_only"
    assert "search_1688_by_image" in contract["mcp_tools"]["koko_1688_image_search"]
    assert contract["delivery_boundary"]["sell"]
    assert contract["delivery_boundary"]["do_not_sell"]


def test_temu_reference_only_never_enters_queue():
    module = load_dry_run_module()
    result = module.run_dry_run()
    temu = next(source for source in result["sources"] if source["source_platform"] == "temu")
    assert temu["listing_policy"] == "reference_only"
    assert temu["collection_eligibility"] == "not_eligible"
    queued_ids = {item["source_product_id"] for item in result["dianxiaomi_queue"]["queue"]}
    assert temu["source_product_id"] not in queued_ids
    rejected = {item["source_product_id"]: item for item in result["dianxiaomi_queue"]["rejected"]}
    assert "Only Amazon" in rejected[temu["source_product_id"]]["reason"]


def test_dry_run_outputs_new_metric_mappings_and_default_queue_respects_acceptance_gate():
    module = load_dry_run_module()
    result = module.run_dry_run()
    normalized = result["normalized_records"]
    assert normalized["amazon_source_chinese_keys"]["source_metrics"]["monthly_sales"] == 55650
    assert normalized["amazon_source_chinese_keys"]["source_metrics"]["review_count"] == 16198
    assert normalized["temu_reference"]["trend_metrics"]["monthly_sales"] == 12728
    assert normalized["temu_reference"]["trend_metrics"]["review_count"] == 163
    assert result["dianxiaomi_queue"]["queue"] == []
    amazon = next(item for item in result["decisions"] if item["source_platform"] == "amazon")
    assert amazon["acceptance_gate_summary"]["status"] == "reject"
    assert amazon["queue_eligible"] is False


def test_only_amazon_pass_eligible_can_enter_queue():
    module = load_dry_run_module()
    supplier = module.fixture_data()["mcp_recall"]["result"]["candidates"][0]
    amazon = module.apply_listing_policy(module.fixture_data()["amazon_candidate"])
    pass_decision = module.decide(amazon, supplier)
    pass_decision["exact_same_product_gate"]["status"] = "pass"
    pass_decision["visual_evidence"]["visual_gate_status"] = "pass"
    pass_decision["decision"] = "pass"
    pass_decision["collection_eligibility"] = "eligible"
    review_decision = module.decide(amazon, supplier)
    temu_decision = module.decide(module.fixture_data()["temu_reference"], supplier)

    queue = module.build_dianxiaomi_queue(
        [pass_decision, review_decision, temu_decision],
        {supplier["offer_id"]: supplier},
    )
    assert [item["source_product_id"] for item in queue["queue"]] == [amazon["source_product_id"]]
    rejected_reasons = [item["reason"] for item in queue["rejected"]]
    assert any("not pass" in reason for reason in rejected_reasons)
    assert any("Only Amazon" in reason for reason in rejected_reasons)


def test_report_file_can_be_generated():
    module = load_dry_run_module()
    result = module.run_dry_run()
    module.write_outputs(result)
    assert REPORT_PATH.exists()
    text = REPORT_PATH.read_text(encoding="utf-8")
    assert "Koko Running v1.0.0 P0 Value Loop Dry Run" in text
    assert "decision-gated Koko value loop" in text
    assert "Active Acceptance Scenarios" in text
