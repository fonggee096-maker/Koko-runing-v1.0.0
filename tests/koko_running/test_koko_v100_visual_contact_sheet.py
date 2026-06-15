from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
DRY_RUN_PATH = PACKAGE_DIR / "koko_v100_value_loop_dry_run.py"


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


def result_and_report():
    module = load_dry_run_module()
    result = module.run_dry_run()
    return module, result, module.render_report(result)


def test_contact_sheet_files_exist_for_visual_evidence():
    _, result, _ = result_and_report()

    amazon_items = [item for item in result["decisions"] if item["source_platform"] == "amazon"]
    assert len(amazon_items) >= 4
    for decision in amazon_items:
        evidence = decision["visual_evidence"]
        contact_sheet = PACKAGE_DIR / evidence["contact_sheet_path"]
        assert contact_sheet.exists()
        assert contact_sheet.suffix == ".svg"
        assert "fixture://local-placeholder/" in evidence["source_image_ref"]
        assert "fixture://local-placeholder/" in evidence["supplier_image_ref"]


def test_each_amazon_exact_gate_decision_has_visual_evidence_contract():
    _, result, _ = result_and_report()

    for decision in result["decisions"]:
        if decision["source_platform"] != "amazon":
            continue
        evidence = decision["visual_evidence"]
        assert evidence["source_image_ref"]
        assert evidence["supplier_image_ref"]
        assert evidence["contact_sheet_path"].startswith("out/contact_sheets/")
        assert evidence["visual_checks"]
        assert isinstance(evidence["visual_mismatch_reasons"], list)
        assert evidence["visual_gate_status"] in {"pass", "review", "reject"}
        assert decision["exact_same_product_gate"]["visual_evidence"] == evidence


def test_visual_positive_pass_still_needs_acceptance_scenario_to_queue():
    _, result, _ = result_and_report()
    decision = next(item for item in result["decisions"] if item["source_product_id"] == "amazon-run-v100-001")

    assert decision["exact_same_product_gate"]["gate_status"] == "pass"
    assert decision["visual_evidence"]["visual_gate_status"] == "pass"
    assert decision["acceptance_gate_summary"]["status"] == "reject"
    assert decision["queue_eligible"] is False
    assert result["dianxiaomi_queue"]["queue"] == []


def test_visual_negative_reject_or_review_cannot_queue():
    _, result, _ = result_and_report()
    negatives = [
        item
        for item in result["decisions"]
        if item["source_platform"] == "amazon" and item["source_product_id"] != "amazon-run-v100-001"
    ]

    assert len(negatives) >= 3
    for decision in negatives:
        assert decision["visual_evidence"]["visual_gate_status"] in {"reject", "review"}
        assert decision["queue_eligible"] is False
        assert decision["decision"] in {"reject", "review"}


def test_temu_visual_reference_only_and_never_queue_eligible():
    _, result, _ = result_and_report()
    temu = next(item for item in result["decisions"] if item["source_platform"] == "temu")

    assert temu["visual_evidence"]["visual_gate_status"] in {"reference_only", "not_applicable"}
    assert temu["queue_eligible"] is False
    assert all(item["source_product_id"] != temu["source_product_id"] for item in result["dianxiaomi_queue"]["queue"])


def test_report_contains_contact_sheet_paths_and_no_live_statement():
    _, result, report = result_and_report()

    assert "## Visual Evidence / Contact Sheet" in report
    assert "offline audit evidence" in report
    assert "do not prove live image fetching is complete" in report
    for item in result["contact_sheet_evidence"]:
        assert item["contact_sheet_path"] in report


def test_673765443659_stays_visual_reject_and_not_queued():
    _, result, _ = result_and_report()
    decision = next(item for item in result["decisions"] if item["supplier_candidate_id"] == "673765443659")

    assert decision["exact_same_product_gate"]["gate_status"] == "reject"
    assert decision["visual_evidence"]["visual_gate_status"] == "reject"
    assert decision["decision"] == "reject"
    assert decision["queue_eligible"] is False
