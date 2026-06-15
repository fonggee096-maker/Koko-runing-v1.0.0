"""Shared Koko collection gate service.

This module owns the rules for what can enter the Dianxiaomi collection
queue. It is intentionally port-free and UI-free so Hermes Agent, Codex,
WebUI compatibility code, and future desktop UI all use the same gate.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCENE6_COLLECTION_QUEUE_SCHEMA = "koko_running.v1_0_0.scene6_collection_queue.v1"
REVIEW_SELECTED_QUEUE_SCHEMA = "koko_running.v1_0_0.review_selected_collection_queue.v1"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compact_price(value: Any) -> str:
    if isinstance(value, dict):
        amount = value.get("amount")
        currency = value.get("currency")
        if amount in (None, ""):
            return ""
        return f"{currency} {amount}".strip() if currency else str(amount)
    return str(value or "")


def source_by_id(result: dict[str, Any], source_id: Any) -> dict[str, Any]:
    for source in result.get("sources") or []:
        if str(source.get("source_product_id") or "") == str(source_id or ""):
            return source
    return {}


def supplier_by_id(result: dict[str, Any], supplier_id: Any) -> dict[str, Any]:
    for supplier in result.get("supplier_candidates") or []:
        if str(supplier.get("supplier_candidate_id") or supplier.get("offer_id") or "") == str(supplier_id or ""):
            return supplier
    return {}


def collection_gate_reason(decision: dict[str, Any], supplier: dict[str, Any] | None = None) -> str:
    supplier = supplier or {}
    source_platform = decision.get("source_platform")
    if source_platform == "temu":
        return "temu_reference_only_never_enters_collection"
    if source_platform != "amazon":
        return "unsupported_source_platform_for_collection"
    if decision.get("decision") == "reject":
        return "decision_reject"
    if decision.get("decision") == "blocked":
        return "decision_blocked"
    if decision.get("decision") != "pass":
        return "not_pass_collection_gate"
    if decision.get("listing_allowed") is not True:
        return "listing_not_allowed"
    if decision.get("collection_eligibility") != "eligible":
        return "collection_eligibility_not_eligible"
    if decision.get("queue_eligible") is not True:
        return "queue_eligible_false"
    if not decision.get("supplier_candidate_id"):
        return "missing_supplier_candidate"
    if not supplier.get("product_url"):
        return "missing_1688_product_url_for_scene6"
    return "eligible"


def collection_gate_passes(decision: dict[str, Any], supplier: dict[str, Any] | None = None) -> bool:
    return collection_gate_reason(decision, supplier) == "eligible"


def pass_decisions_for_collection(decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in decisions
        if item.get("source_platform") == "amazon"
        and item.get("decision") == "pass"
        and item.get("listing_allowed") is True
        and item.get("collection_eligibility") == "eligible"
        and item.get("queue_eligible") is True
    ]


def review_decisions_for_collection(decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in decisions
        if item.get("source_platform") == "amazon" and item.get("decision") in {"review_to_user_confirm", "review"}
    ]


def collection_handoff_plan(decisions: list[dict[str, Any]], queue: dict[str, Any]) -> dict[str, Any]:
    pass_decisions = pass_decisions_for_collection(decisions)
    review_decisions = review_decisions_for_collection(decisions)
    if int(queue.get("selected_count") or 0) > 0:
        return {
            "status": "waiting_user_confirmation",
            "reason": "UserConfirmationRequired",
            "pass_decision_count": len(pass_decisions),
            "review_decision_count": len(review_decisions),
        }
    if pass_decisions:
        return {
            "status": "blocked",
            "reason": "pass_product_failed_collection_queue_gate",
            "pass_decision_count": len(pass_decisions),
            "review_decision_count": len(review_decisions),
        }
    if review_decisions:
        return {
            "status": "blocked",
            "reason": "manual_review_required_no_pass_for_dianxiaomi_collection",
            "pass_decision_count": 0,
            "review_decision_count": len(review_decisions),
        }
    return {
        "status": "blocked",
        "reason": "no_pass_product_for_live_collection_attempt",
        "pass_decision_count": 0,
        "review_decision_count": 0,
    }


def selected_collection_row(decision: dict[str, Any], source: dict[str, Any], supplier: dict[str, Any]) -> dict[str, Any]:
    source_id = decision.get("source_product_id")
    supplier_id = decision.get("supplier_candidate_id")
    return {
        "decision_id": decision.get("decision_id"),
        "decision": decision.get("decision"),
        "source_platform": "amazon",
        "asin": source_id,
        "source_title": source.get("title") or "",
        "candidate_title": supplier.get("title") or "",
        "product_url": supplier.get("product_url") or "",
        "supplier_origin_province": supplier.get("province") or decision.get("supplier_origin_province") or "",
        "supplier_cost_price": compact_price(supplier.get("price")),
        "price_text": compact_price(supplier.get("price")),
        "moq": str(supplier.get("moq") or ""),
        "amazon_price": compact_price(source.get("price")),
        "source_product_main_image": {"url": source.get("image_url") or ""},
        "sku_specs_with_images": supplier.get("sku_specs_with_images") or [],
        "supplier_candidate_id": supplier_id,
        "requires_user_confirmation": True,
        "publish_allowed": False,
        "live_collection_attempted": False,
    }


def discarded_collection_row(decision: dict[str, Any], reason: str) -> dict[str, Any]:
    source_platform = decision.get("source_platform")
    return {
        "decision_id": decision.get("decision_id"),
        "source_product_id": decision.get("source_product_id"),
        "source_platform": source_platform,
        "supplier_candidate_id": decision.get("supplier_candidate_id"),
        "decision": decision.get("decision"),
        "discard_reason": reason,
        "listing_policy": decision.get("listing_policy"),
        "reference_only": source_platform == "temu",
        "requires_user_confirmation": False,
        "publish_allowed": False,
    }


def build_scene6_collection_queue(
    result: dict[str, Any],
    decisions: list[dict[str, Any]],
    *,
    source_result_path: str = "out/koko_v100_live_value_loop_result.json",
) -> dict[str, Any]:
    selected_rows: list[dict[str, Any]] = []
    discarded_rows: list[dict[str, Any]] = []
    for decision in decisions:
        source = source_by_id(result, decision.get("source_product_id"))
        supplier = supplier_by_id(result, decision.get("supplier_candidate_id"))
        reason = collection_gate_reason(decision, supplier)
        if reason == "eligible":
            selected_rows.append(selected_collection_row(decision, source, supplier))
        else:
            discarded_rows.append(discarded_collection_row(decision, reason))
    return {
        "schema_version": SCENE6_COLLECTION_QUEUE_SCHEMA,
        "generated_at": now_iso(),
        "source_result_path": source_result_path,
        "selected_count": len(selected_rows),
        "discarded_count": len(discarded_rows),
        "requires_user_confirmation": True,
        "publish_allowed": False,
        "live_collection_attempted": False,
        "selected_rows": selected_rows,
        "discarded_rows": discarded_rows,
    }


def build_review_selected_queue(
    *,
    source_queue: dict[str, Any],
    selected_ids: set[str],
    source_result_path: str,
    source_queue_path: str,
    approval: dict[str, Any],
) -> dict[str, Any]:
    source_selected = source_queue.get("selected_rows") or []
    selected_rows = [
        dict(row, publish_allowed=False, live_collection_attempted=False)
        for row in source_selected
        if str(row.get("decision_id") or "") in selected_ids
    ]
    discarded_rows = []
    for row in (source_queue.get("selected_rows") or []) + (source_queue.get("discarded_rows") or []):
        if str(row.get("decision_id") or "") not in selected_ids:
            discarded_rows.append(dict(row, publish_allowed=False))
    return {
        "schema_version": REVIEW_SELECTED_QUEUE_SCHEMA,
        "generated_at": now_iso(),
        "source_result_path": source_result_path,
        "source_queue_path": source_queue_path,
        "selected_count": len(selected_rows),
        "discarded_count": len(discarded_rows),
        "requires_user_confirmation": True,
        "publish_allowed": False,
        "publish_attempted": False,
        "live_collection_attempted": False,
        "review_summary": {
            "approved_count": len(selected_rows),
            "ignored_count": len(approval.get("ignored_ids") or []),
            "pending_review_count": sum(1 for review in (approval.get("row_reviews") or {}).values() if review.get("action") == "review"),
            "rejected_count": sum(1 for review in (approval.get("row_reviews") or {}).values() if review.get("action") == "reject"),
        },
        "selected_rows": selected_rows,
        "discarded_rows": discarded_rows,
    }


def path_for_payload(path: str | Path | None) -> str:
    return "" if path is None else Path(path).as_posix()
