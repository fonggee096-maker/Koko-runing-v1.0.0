from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
DELIVERY_DIR = PACKAGE_DIR / "user-delivery-package"
INDEX_PATH = DELIVERY_DIR / "delivery_index.json"
LEGACY_TERMS = [
    "demo" + "-package",
    "demo" + "_index",
    "demo" + "_summary",
    "user" + "_demo" + "_report",
    "demo" + " package",
    "Demo" + " Package",
    "演示" + "材料",
    "演示" + "包",
    "分享" + "材料",
    "观众" + "材料",
]


def load_index() -> dict:
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def test_user_delivery_package_key_files_exist():
    for filename in [
        "README.md",
        "delivery_report.md",
        "product_value_story.md",
        "acceptance_checklist.md",
        "delivery_index.json",
        "delivery_summary.md",
    ]:
        assert (DELIVERY_DIR / filename).exists()


def test_delivery_index_is_parseable_and_offline_dry_run():
    index = load_index()

    assert index["package_version"] == "1.0.0"
    assert index["package_type"] == "user_delivery_package"
    assert index["intended_recipient"] == "end_user"
    assert index["dry_run"] is True
    assert index["live_network_called"] is False
    assert index["live_business_actions_executed"] is False
    assert index["delivery_boundary"]["mode"] == "dry_run_offline_fixture"
    assert index["delivery_boundary"]["real_collection_executed"] is False
    assert index["delivery_boundary"]["real_listing_published"] is False
    assert index["source_result_path"] == "out/koko_v100_value_loop_result.json"
    assert index["source_report_path"] == "out/koko_v100_value_loop_report.md"


def test_user_delivery_fields_are_present():
    index = load_index()

    assert index["user_task"]["model"] == "高增长模型"
    assert "运动跑步腰包" in index["user_task"]["category"]
    assert "带电" in index["user_task"]["exclusions"]
    assert index["user_acceptance_status"]["delivery_boundary_visible"] == "pass"
    assert "delivery_report" in index["user_facing_files"]


def test_queue_is_empty_when_active_acceptance_scenario_blocks_amazon_source():
    index = load_index()

    assert index["active_acceptance_scenarios"][0]["scenario_id"] == "user_test_20260613_high_threshold_selection"
    assert index["queue_source_ids"] == []
    assert index["recommended_collection"] == []
    rejected = next(item for item in index["rejected"] if item["source_product_id"] == "amazon-run-v100-001")
    assert rejected["queue_eligible"] is False
    assert rejected["acceptance_gate_summary"]["status"] == "reject"


def test_temu_is_reference_only_and_not_queued():
    index = load_index()
    reference_ids = [item["source_product_id"] for item in index["reference_only"]]

    assert "temu-run-v100-001" in reference_ids
    assert "temu-run-v100-001" not in index["queue_source_ids"]
    temu = next(item for item in index["reference_only"] if item["source_product_id"] == "temu-run-v100-001")
    assert temu["operational_judgment"] == "仅供参考"
    assert temu["listing_policy"] == "reference_only"
    assert temu["queue_eligible"] is False


def test_673765443659_is_rejected():
    index = load_index()
    rejected_supplier_ids = [item["supplier_candidate_id"] for item in index["rejected"]]

    assert "673765443659" in rejected_supplier_ids
    rejected = next(item for item in index["rejected"] if item["supplier_candidate_id"] == "673765443659")
    assert rejected["operational_judgment"] == "放弃"
    assert rejected["queue_eligible"] is False


def test_contact_sheet_paths_exist():
    index = load_index()

    assert index["contact_sheets"]
    for relative_path in index["contact_sheets"]:
        path = PACKAGE_DIR / relative_path
        assert path.exists()
        assert path.suffix == ".svg"


def test_user_report_contains_required_customer_delivery_language():
    report = (DELIVERY_DIR / "delivery_report.md").read_text(encoding="utf-8")

    for phrase in [
        "用户交付报告",
        "推荐采集",
        "无推荐采集",
        "仅供参考",
        "放弃",
        "店小秘 dry-run",
        "active acceptance scenario",
        "offline fixture",
        "用户验收",
    ]:
        assert phrase in report


def test_user_facing_copy_does_not_position_package_as_presentation_material():
    text = "\n".join(
        path.read_text(encoding="utf-8") for path in DELIVERY_DIR.iterdir() if path.suffix == ".md"
    )
    for bad in LEGACY_TERMS:
        assert bad not in text


def test_current_delivery_package_and_test_do_not_contain_legacy_naming():
    paths = [
        path
        for path in PACKAGE_DIR.rglob("*")
        if path.is_file() and path.suffix in {".json", ".md", ".py", ".svg"}
    ]
    paths.append(Path(__file__))

    hits = []
    for path in paths:
        content = path.read_text(encoding="utf-8")
        for term in LEGACY_TERMS:
            if term in content:
                hits.append(f"{path}:{term}")

    assert hits == []


def test_user_delivery_package_sensitive_scan_is_clean():
    pattern = re.compile(r"Bearer|Authorization|cookie|api_key|token|sk-", re.IGNORECASE)

    for path in DELIVERY_DIR.iterdir():
        if path.is_file() and path.suffix in {".md", ".json"}:
            content = path.read_text(encoding="utf-8")
            assert pattern.search(content) is None, path
