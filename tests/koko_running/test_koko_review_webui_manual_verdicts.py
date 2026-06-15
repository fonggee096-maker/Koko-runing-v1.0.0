from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
WEBUI_SERVER_PATH = PACKAGE_DIR / "scripts" / "koko_review_webui_server.py"


def load_webui_server():
    spec = importlib.util.spec_from_file_location("koko_review_webui_server", WEBUI_SERVER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_review_webui_saves_manual_verdicts_without_collecting(tmp_path):
    server = load_webui_server()
    server.IMAGE_REVIEW_VERDICTS_PATH = tmp_path / "1688_manual_image_review_verdicts.json"
    server.COMPLIANCE_REVIEW_VERDICTS_PATH = tmp_path / "compliance_manual_review_verdicts.json"
    state = server.build_state()
    row = next(
        item
        for item in state["rows"]
        if item["source_platform"] == "amazon" and item.get("supplier_candidate_id")
    )

    result = server.save_manual_verdicts(
        {
            row["id"]: {
                "same_product_verdict": "pass",
                "compliance_verdict": "pass",
                "note": "manual image and compliance check passed",
            }
        },
        reviewer="tester",
    )

    image_payload = json.loads(server.IMAGE_REVIEW_VERDICTS_PATH.read_text(encoding="utf-8"))
    compliance_payload = json.loads(server.COMPLIANCE_REVIEW_VERDICTS_PATH.read_text(encoding="utf-8"))
    image_verdict = image_payload["verdicts"][0]
    compliance_verdict = compliance_payload["verdicts"][0]

    assert result["status"] == "manual_verdicts_saved"
    assert result["publish_attempted"] is False
    assert result["collection_attempted"] is False
    assert image_verdict["source_product_id"] == row["source_product_id"]
    assert image_verdict["supplier_candidate_id"] == row["supplier_candidate_id"]
    assert image_verdict["verdict"] == "pass"
    assert image_verdict["reviewer"] == "tester"
    assert compliance_verdict["source_product_id"] == row["source_product_id"]
    assert compliance_verdict["brand_logo"] == "pass"
    assert compliance_verdict["patent_design"] == "pass"
    assert compliance_verdict["eu_qualification"] == "pass"
    assert compliance_verdict["restricted_category"] == "pass"
