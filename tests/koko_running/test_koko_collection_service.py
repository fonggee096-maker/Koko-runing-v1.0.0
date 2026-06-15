from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
SERVICE_PATH = PACKAGE_DIR / "koko_collection_service.py"


def load_collection_service():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_collection_service", SERVICE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shared_scene6_collection_gate_only_selects_pass_eligible_amazon_with_supplier_url():
    service = load_collection_service()
    result = {
        "sources": [
            {"source_product_id": "B0PASS", "source_platform": "amazon", "title": "Pass item", "price": 19.99},
            {"source_product_id": "B0REVIEW", "source_platform": "amazon", "title": "Review item", "price": 21.99},
            {"source_product_id": "TMU1", "source_platform": "temu", "title": "Temu item", "price": 8.99},
        ],
        "supplier_candidates": [
            {"supplier_candidate_id": "1688PASS", "product_url": "https://detail.1688.com/offer/pass.html", "title": "Pass item", "price": 20},
            {"supplier_candidate_id": "1688REVIEW", "product_url": "https://detail.1688.com/offer/review.html", "title": "Review item", "price": 20},
            {"supplier_candidate_id": "1688TEMU", "product_url": "https://detail.1688.com/offer/temu.html", "title": "Temu item", "price": 20},
        ],
    }
    decisions = [
        {
            "decision_id": "d-pass",
            "decision": "pass",
            "source_platform": "amazon",
            "source_product_id": "B0PASS",
            "supplier_candidate_id": "1688PASS",
            "listing_allowed": True,
            "collection_eligibility": "eligible",
            "queue_eligible": True,
        },
        {
            "decision_id": "d-review",
            "decision": "review_to_user_confirm",
            "source_platform": "amazon",
            "source_product_id": "B0REVIEW",
            "supplier_candidate_id": "1688REVIEW",
            "listing_allowed": True,
            "collection_eligibility": "manual_review_required",
            "queue_eligible": False,
        },
        {
            "decision_id": "d-temu",
            "decision": "pass",
            "source_platform": "temu",
            "source_product_id": "TMU1",
            "supplier_candidate_id": "1688TEMU",
            "listing_allowed": False,
            "collection_eligibility": "not_eligible",
            "queue_eligible": False,
        },
    ]

    queue = service.build_scene6_collection_queue(result, decisions, source_result_path="out/result.json")

    assert queue["schema_version"] == service.SCENE6_COLLECTION_QUEUE_SCHEMA
    assert queue["selected_count"] == 1
    assert queue["selected_rows"][0]["decision_id"] == "d-pass"
    discard_reasons = {row["decision_id"]: row["discard_reason"] for row in queue["discarded_rows"]}
    assert discard_reasons["d-review"] == "not_pass_collection_gate"
    assert discard_reasons["d-temu"] == "temu_reference_only_never_enters_collection"


def test_shared_review_selected_queue_preserves_no_publish_boundary():
    service = load_collection_service()
    source_queue = {
        "selected_rows": [
            {"decision_id": "d-pass", "source_platform": "amazon", "product_url": "https://detail.1688.com/offer/pass.html"}
        ],
        "discarded_rows": [
            {"decision_id": "d-review", "source_platform": "amazon", "discard_reason": "not_pass_collection_gate"},
            {"decision_id": "d-temu", "source_platform": "temu", "discard_reason": "temu_reference_only_never_enters_collection"},
        ],
    }
    approval = {
        "selected_ids": ["d-pass"],
        "ignored_ids": ["d-review"],
        "row_reviews": {
            "d-pass": {"action": "approve"},
            "d-review": {"action": "review"},
            "d-temu": {"action": "reject"},
        },
    }

    queue = service.build_review_selected_queue(
        source_queue=source_queue,
        selected_ids={"d-pass"},
        source_result_path="out/result.json",
        source_queue_path="out/koko_scene6_collection_queue.json",
        approval=approval,
    )

    assert queue["schema_version"] == service.REVIEW_SELECTED_QUEUE_SCHEMA
    assert queue["selected_count"] == 1
    assert queue["publish_allowed"] is False
    assert queue["publish_attempted"] is False
    assert queue["live_collection_attempted"] is False
    assert queue["selected_rows"][0]["publish_allowed"] is False
    assert queue["review_summary"]["approved_count"] == 1


def test_shared_collection_handoff_plan_classifies_waiting_review_and_no_pass():
    service = load_collection_service()
    pass_decision = {
        "decision": "pass",
        "source_platform": "amazon",
        "listing_allowed": True,
        "collection_eligibility": "eligible",
        "queue_eligible": True,
    }
    review_decision = {
        "decision": "review_to_user_confirm",
        "source_platform": "amazon",
        "listing_allowed": True,
        "collection_eligibility": "manual_review_required",
        "queue_eligible": False,
    }

    waiting = service.collection_handoff_plan([pass_decision], {"selected_count": 1})
    blocked_pass = service.collection_handoff_plan([pass_decision], {"selected_count": 0})
    blocked_review = service.collection_handoff_plan([review_decision], {"selected_count": 0})
    blocked_empty = service.collection_handoff_plan([], {"selected_count": 0})

    assert waiting["status"] == "waiting_user_confirmation"
    assert waiting["reason"] == "UserConfirmationRequired"
    assert blocked_pass["reason"] == "pass_product_failed_collection_queue_gate"
    assert blocked_review["reason"] == "manual_review_required_no_pass_for_dianxiaomi_collection"
    assert blocked_empty["reason"] == "no_pass_product_for_live_collection_attempt"
