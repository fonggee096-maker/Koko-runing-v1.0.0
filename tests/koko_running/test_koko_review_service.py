from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
SERVICE_PATH = PACKAGE_DIR / "koko_review_service.py"


def load_review_service():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_review_service", SERVICE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_review_service_exposes_port_free_state_and_gate_paths():
    service = load_review_service()
    state = service.build_state()

    assert state["schema_version"] == service.SCHEMA_VERSION
    assert state["safe_boundary"]["no_publish"] is True
    assert "rows" in state
    assert state["paths"]["image_review_verdicts"] == "out/1688_manual_image_review_verdicts.json"
    assert state["paths"]["compliance_review_verdicts"] == "out/compliance_manual_review_verdicts.json"


def test_title_zh_summary_does_not_label_garden_hose_as_sports_accessory():
    service = load_review_service()

    hose_summary = service.title_zh_summary(
        "Flexzilla Garden Hose 5/8 in. x 50 ft., Lightweight All-Weather Water Hose",
        "amazon",
    )
    nozzle_summary = service.title_zh_summary("Heavy Duty Garden Hose Nozzle with 7 Adjustable Spray Patterns", "amazon")
    unknown_summary = service.title_zh_summary("Universal household tool organizer", "amazon")

    assert "园艺浇灌水管" in hose_summary
    assert "园艺浇灌水枪/水管喷嘴" in nozzle_summary
    assert "运动配件" not in hose_summary
    assert "功能型商品（待确认类目）" in unknown_summary


def test_current_review_rows_do_not_mislabel_hose_products_as_sports_accessories():
    service = load_review_service()
    state = service.build_state()
    hose_rows = [
        row
        for row in state["rows"]
        if "hose" in (row.get("title_en") or row.get("title") or "").lower()
    ]

    assert hose_rows
    assert all("运动配件" not in row["title_zh"] for row in hose_rows)
    assert any("园艺浇灌" in row["title_zh"] for row in hose_rows)


def test_review_service_saves_manual_verdicts_without_webui_or_port(tmp_path):
    service = load_review_service()
    service.IMAGE_REVIEW_VERDICTS_PATH = tmp_path / "1688_manual_image_review_verdicts.json"
    service.COMPLIANCE_REVIEW_VERDICTS_PATH = tmp_path / "compliance_manual_review_verdicts.json"
    state = service.build_state()
    row = next(
        item
        for item in state["rows"]
        if item["source_platform"] == "amazon" and item.get("supplier_candidate_id")
    )

    result = service.save_manual_verdicts(
        {
            row["id"]: {
                "same_product_verdict": "pass",
                "compliance_verdict": "pass",
                "note": "checked in desktop flow",
            }
        },
        reviewer="desktop",
    )

    image_payload = json.loads(service.IMAGE_REVIEW_VERDICTS_PATH.read_text(encoding="utf-8"))
    compliance_payload = json.loads(service.COMPLIANCE_REVIEW_VERDICTS_PATH.read_text(encoding="utf-8"))

    assert result["status"] == "manual_verdicts_saved"
    assert result["collection_attempted"] is False
    assert result["publish_attempted"] is False
    assert image_payload["verdicts"][0]["verdict"] == "pass"
    assert image_payload["verdicts"][0]["reviewer"] == "desktop"
    assert compliance_payload["verdicts"][0]["brand_logo"] == "pass"

    refreshed_state = service.build_state()
    refreshed_row = next(item for item in refreshed_state["rows"] if item["id"] == row["id"])
    assert refreshed_row["same_product_verdict"] == "pass"
    assert refreshed_row["compliance_verdict"] == "pass"
    assert refreshed_row["manual_review_note"] == "checked in desktop flow"


def test_review_service_collect_command_uses_current_python_interpreter(monkeypatch, tmp_path):
    service = load_review_service()
    service.SELECTED_QUEUE_PATH = tmp_path / "selected_queue.json"
    service.COLLECT_RESULT_PATH = tmp_path / "collect_result.json"
    commands: list[list[str]] = []

    monkeypatch.setattr(service, "build_selected_queue", lambda selected_ids, row_reviews=None: {"selected_count": 0})
    monkeypatch.setattr(service, "read_json", lambda path, default: {})
    monkeypatch.setattr(service, "write_json", lambda path, payload: None)

    def fake_run(command, **kwargs):
        commands.append(command)

        class Completed:
            returncode = 0

        return Completed()

    monkeypatch.setattr(service.subprocess, "run", fake_run)

    result = service.run_collect([], live=False)

    assert commands
    assert commands[0][0] == sys.executable
    assert result["publish_attempted"] is False


def test_review_service_prefers_latest_live_handoff_status_over_stale_confirmed(tmp_path):
    service = load_review_service()
    service.LIVE_RESULT_PATH = tmp_path / "result.json"
    service.SOURCE_QUEUE_PATH = tmp_path / "queue.json"
    service.CONFIRMED_RESULT_PATH = tmp_path / "confirmed.json"
    service.APPROVAL_STATE_PATH = tmp_path / "approval.json"
    service.LIVE_RESULT_PATH.write_text(
        json.dumps(
            {
                "source_task": {},
                "sources": [],
                "decisions": [],
                "amazon_sample_count": 0,
                "supplier_candidates": [],
                "live_collection_result": "blocked",
                "dianxiaomi_handoff": {"status": "blocked"},
            }
        ),
        encoding="utf-8",
    )
    service.SOURCE_QUEUE_PATH.write_text(json.dumps({"selected_rows": [], "discarded_rows": []}), encoding="utf-8")
    service.CONFIRMED_RESULT_PATH.write_text(json.dumps({"status": "completed"}), encoding="utf-8")

    state = service.build_state()

    assert state["summary"]["dianxiaomi_status"] == "blocked"
