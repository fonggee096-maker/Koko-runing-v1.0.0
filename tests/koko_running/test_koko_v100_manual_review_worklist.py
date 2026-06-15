from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
LIVE_PATH = PACKAGE_DIR / "koko_v100_live_value_loop.py"


def load_live_module():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_v100_live_value_loop", LIVE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_manual_review_worklist_groups_required_human_actions():
    module = load_live_module()
    result = {
        "dianxiaomi_handoff": {
            "status": "waiting_user_confirmation",
            "collection_queue_path": "out/koko_scene6_collection_queue.json",
        },
        "acceptance_field_matrix": [
            {
                "source_product_id": "B0TEST",
                "supplier_candidate_id": "1688TEST",
                "criterion_id": "seller_count_ge_2",
                "status": "review",
                "reason": "estimated numeric evidence is inside required range; manual verification required",
                "evidence": {"value": 3.0, "evidence_quality": "estimated"},
            }
        ],
        "seller_count_enrichment": [
            {
                "source_product_id": "B0TEST",
                "query": "sink caddy organizer",
                "status": "estimated",
                "candidate_count": 12,
                "same_product_candidate_count": 3,
                "same_product_seller_count_estimated": 3,
                "identity_basis": "seller_name_or_asin_brand_proxy",
                "same_product_previews": [
                    {
                        "asin": "B0OTHER",
                        "title": "Sink caddy organizer",
                        "seller_identity": "seller:abc",
                        "score": 5,
                    }
                ],
                "manual_review_guidance": "review-only evidence",
            }
        ],
    }
    decisions = [
        {
            "source_platform": "amazon",
            "source_product_id": "B0TEST",
            "supplier_candidate_id": "1688TEST",
            "exact_same_product_gate": {"gate_status": "review", "manual_image_review": {"status": "pending"}},
            "visual_evidence": {"contact_sheet_path": "out/live_contact_sheets/B0TEST_1688TEST.html"},
            "compliance_review": {"status": "review", "reason": "manual compliance review is incomplete"},
        }
    ]

    worklist = module.build_manual_review_worklist(result, decisions)

    assert worklist["task_count"] == 4
    assert worklist["action_type_counts"] == {
        "1688_image_same_product_review": 1,
        "compliance_logo_patent_eu_review": 1,
        "dianxiaomi_user_confirmation": 1,
        "estimated_field_manual_verification": 1,
    }
    action_types = {item["action_type"] for item in worklist["tasks"]}
    assert "1688_image_same_product_review" in action_types
    assert "compliance_logo_patent_eu_review" in action_types
    assert "estimated_field_manual_verification" in action_types
    assert "dianxiaomi_user_confirmation" in action_types
    estimated_task = next(item for item in worklist["tasks"] if item["action_type"] == "estimated_field_manual_verification")
    assert estimated_task["estimation_evidence"]["query"] == "sink caddy organizer"
    assert estimated_task["estimation_evidence"]["candidate_count"] == 12
    assert estimated_task["estimation_evidence"]["same_product_previews"][0]["asin"] == "B0OTHER"
    assert estimated_task["estimation_evidence"]["manual_review_guidance"] == "review-only evidence"


def test_scene6_collection_queue_only_accepts_pass_eligible_amazon_products():
    module = load_live_module()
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

    queue = module.build_scene6_collection_queue(result, decisions)

    assert queue["selected_count"] == 1
    assert queue["selected_rows"][0]["decision_id"] == "d-pass"
    discard_reasons = {row["decision_id"]: row["discard_reason"] for row in queue["discarded_rows"]}
    assert discard_reasons["d-review"] == "not_pass_collection_gate"
    assert discard_reasons["d-temu"] == "temu_reference_only_never_enters_collection"


def test_manual_review_replay_recomputes_decision_and_queue_eligibility(tmp_path):
    module = load_live_module()
    module.MANUAL_1688_IMAGE_REVIEW_PATH = tmp_path / "1688_manual_image_review_verdicts.json"
    module.COMPLIANCE_MANUAL_REVIEW_PATH = tmp_path / "compliance_manual_review_verdicts.json"
    module.MANUAL_REVIEW_WORKLIST_PATH = tmp_path / "manual_review_worklist.json"
    module.MANUAL_1688_IMAGE_REVIEW_PATH.write_text(
        json.dumps(
            {
                "verdicts": [
                    {
                        "source_product_id": "B0PASS",
                        "supplier_candidate_id": "1688PASS",
                        "verdict": "pass",
                        "reviewer": "tester",
                        "reviewed_at": "2026-06-14T12:00:00+08:00",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    module.COMPLIANCE_MANUAL_REVIEW_PATH.write_text(
        json.dumps(
            {
                "verdicts": [
                    {
                        "source_product_id": "B0PASS",
                        "brand_logo": "pass",
                        "patent_design": "pass",
                        "eu_qualification": "pass",
                        "restricted_category": "pass",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    result = {
        "sources": [
            {
                "source_product_id": "B0PASS",
                "source_platform": "amazon",
                "listing_allowed": True,
                "listing_policy": "allowed_candidate",
                "collection_eligibility": "eligible",
                "title": "Kitchen sink caddy organizer",
                "price": 19.99,
                "category": "Kitchen Sink Organizers",
                "source_metrics": {
                    "child_monthly_sales_midpoint": 1200,
                    "days_since_listing": 30,
                    "functional_use_case_status": "pass",
                    "variant_count": 1,
                    "fulfillment_method_normalized": "FBA",
                    "seller_count": 3,
                    "temu_competition_count": 1,
                },
            }
        ],
        "supplier_candidates": [
            {
                "source_product_id": "B0PASS",
                "supplier_candidate_id": "1688PASS",
                "title": "Kitchen sink caddy organizer",
                "price": 20,
            }
        ],
        "decisions": [
            {
                "source_product_id": "B0PASS",
                "source_platform": "amazon",
                "supplier_candidate_id": "1688PASS",
                "listing_allowed": True,
                "listing_policy": "allowed_candidate",
                "collection_eligibility": "needs_review",
                "risk_scan": {"matched": False},
                "risk_flags": [],
                "score": 80,
                "score_breakdown": {},
                "reasons": ["manual review pending"],
                "pricing": {"net_margin": 0.5},
                "exact_same_product_gate": {"gate_status": "review", "reasons": ["manual image review pending"]},
                "visual_evidence": {"visual_gate_status": "review", "visual_mismatch_reasons": ["manual image review pending"]},
                "compliance_review": {"status": "review"},
                "acceptance_gates": {},
                "acceptance_gate_summary": {"status": "review", "reasons": []},
                "decision": "review_to_user_confirm",
                "queue_eligible": False,
                "next_action": "manual_review_before_collection",
                "operational_judgment": "人工复核",
            }
        ],
        "acceptance_field_matrix": [],
        "dianxiaomi_handoff": {"status": "not_attempted"},
    }

    replayed = module.replay_manual_review_result(result)
    decision = replayed["decisions"][0]

    assert decision["decision"] == "pass"
    assert decision["collection_eligibility"] == "eligible"
    assert decision["queue_eligible"] is True
    assert decision["exact_same_product_gate"]["gate_status"] == "pass"
    assert decision["compliance_review"]["status"] == "pass"
    assert decision["acceptance_gate_summary"]["status"] == "pass"
    assert replayed["manual_review_replay"]["changed_decision_count"] == 1


def test_seller_count_enrichment_attaches_estimation_evidence_to_source_metrics():
    module = load_live_module()
    source = {
        "source_product_id": "B0SOURCE",
        "title": "Kitchen sink caddy organizer",
        "source_metrics": {},
    }
    result = module.default_result(sample_limit=1, supplier_limit=1, runtime_config={"max_runtime_seconds": 60})

    original_call = module.call_sorftime
    try:
        module.call_sorftime = lambda *args, **kwargs: [
            {
                "asin": "B0OTHER",
                "title": "Kitchen sink caddy organizer",
                "brand": "KitchenCo",
                "sellerName": "Seller A",
            }
        ]
        module.enrich_same_product_seller_counts(
            result,
            server=None,
            server_cfg={"timeout": 1},
            tool_name="product_search",
            amazon_samples=[source],
        )
    finally:
        module.call_sorftime = original_call

    evidence = source["source_metrics"]["same_product_seller_count_evidence"]

    assert source["source_metrics"]["same_product_seller_count_estimated"] == 1
    assert evidence["query"]
    assert evidence["candidate_count"] == 1
    assert evidence["same_product_candidate_count"] == 1
    assert evidence["same_product_previews"][0]["asin"] == "B0OTHER"
    assert "review-only" in evidence["manual_review_guidance"]
