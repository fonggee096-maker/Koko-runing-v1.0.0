#!/usr/bin/env python3
"""Local Koko review service.

This module contains the port-free review workflow used by WebUI, future
desktop UI, Hermes Agent, and Codex runners. It only reads/writes local
artifacts and never starts an HTTP server.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from koko_collection_service import build_review_selected_queue as build_shared_review_selected_queue


PACKAGE_DIR = Path(__file__).resolve().parent
WEBUI_DIR = PACKAGE_DIR / "webui"
OUT_DIR = PACKAGE_DIR / "out"
LIVE_RESULT_PATH = OUT_DIR / "koko_v100_live_value_loop_result.json"
SOURCE_QUEUE_PATH = OUT_DIR / "koko_scene6_collection_queue.json"
CONFIRMED_RESULT_PATH = OUT_DIR / "koko_scene6_confirmed_live_result.json"
APPROVAL_STATE_PATH = OUT_DIR / "koko_review_approval_state.json"
SELECTED_QUEUE_PATH = OUT_DIR / "koko_review_selected_collection_queue.json"
COLLECT_RESULT_PATH = OUT_DIR / "koko_review_collect_result.json"
IMAGE_REVIEW_VERDICTS_PATH = OUT_DIR / "1688_manual_image_review_verdicts.json"
COMPLIANCE_REVIEW_VERDICTS_PATH = OUT_DIR / "compliance_manual_review_verdicts.json"
SCENE6_SCRIPT_PATH = PACKAGE_DIR / "scripts" / "koko_scene6_dianxiaomi_live.py"
SCHEMA_VERSION = "koko_running.v1_0_0.review_workbench_state.v1"
APPROVAL_SCHEMA_VERSION = "koko_running.v1_0_0.review_approval_state.v2"

USER_TEXT = {
    "review_to_user_confirm": "建议人工确认",
    "pass": "建议采集",
    "reject": "不建议采集",
    "blocked": "暂不可采",
    "reference_only": "仅供参考",
    "listing_candidate": "可进入采集候选",
    "eligible": "可采集",
    "not_eligible": "不可采集",
    "UserConfirmationRequired": "等待用户确认",
    "preconfirm_only": "仅生成审核队列，未执行真实采集",
    "live_user_confirmed": "已由用户确认采集",
    "negative_potential_index": "潜力指标偏弱",
    "missing_aplus": "页面内容证据不足",
    "category_fit_unclear": "类目匹配不明确",
    "high": "高风险",
    "none": "未发现明显风险",
    "approve": "通过",
    "reject_review": "不通过",
    "review": "待复核",
    "waiting_user_confirmation": "等待用户确认",
    "blocked_user_confirmation_required": "等待用户确认",
    "manual_verdicts_saved": "人工复核结论已保存",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def user_text(value: Any) -> str:
    return USER_TEXT.get(str(value), str(value) if value is not None else "")


def money_label(value: Any, currency: str) -> str:
    if value is None or value == "":
        return f"{currency} —" if currency == "USD" else "CNY ¥—"
    try:
        amount = float(str(value).replace("$", "").replace("¥", "").strip())
        formatted = f"{amount:.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        formatted = str(value).strip()
    if currency == "USD":
        return f"USD ${formatted}"
    if currency == "CNY":
        return f"CNY ¥{formatted}"
    return f"{currency} {formatted}".strip()


def title_zh_summary(title: str, platform: str = "") -> str:
    normalized = title.lower()
    if "garden hose nozzle" in normalized or "hose nozzle" in normalized or "water spray nozzle" in normalized:
        product_type = "园艺浇灌水枪/水管喷嘴"
    elif "garden hose holder" in normalized or "hose holder" in normalized or "hose guide" in normalized or "hose hanger" in normalized:
        product_type = "园艺水管收纳/导向配件"
    elif "garden hose" in normalized or "water hose" in normalized or "expandable hose" in normalized:
        product_type = "园艺浇灌水管"
    elif "weighted vest" in normalized:
        product_type = "负重训练背心"
    elif "waist trimmer" in normalized or "waist trainer" in normalized or "cincher" in normalized:
        product_type = "运动束腰/塑形腰带"
    elif "fanny pack" in normalized or "belt bag" in normalized or "waist pack" in normalized:
        product_type = "跑步腰包/斜挎腰包"
    elif "elastic waist belt" in normalized or "buckle-free" in normalized:
        product_type = "弹力免扣腰带"
    elif "running belt" in normalized:
        product_type = "跑步腰带"
    else:
        product_type = "功能型商品（待确认类目）"
    source = "Amazon" if platform == "amazon" else "Temu" if platform == "temu" else "来源平台"
    return f"{source} {product_type}，中文摘要由本地规则根据英文标题生成。"


def source_url_for(source_platform: str, source_product_id: str, source: dict[str, Any] | None = None) -> str:
    if source and source.get("product_url"):
        return str(source.get("product_url"))
    if source_platform == "amazon" and source_product_id:
        return f"https://www.amazon.com/dp/{source_product_id}"
    return str((source or {}).get("product_url") or "")


def rel(path: str | Path | None) -> str:
    if not path:
        return ""
    text = str(path)
    if text.startswith("http://") or text.startswith("https://"):
        return text
    candidate = Path(text)
    if candidate.is_absolute():
        try:
            return candidate.relative_to(PACKAGE_DIR).as_posix()
        except ValueError:
            return ""
    return candidate.as_posix()


def asset_url(path: str | Path | None) -> str:
    relative = rel(path)
    if not relative:
        return ""
    if relative.startswith("http://") or relative.startswith("https://"):
        return relative
    return "/artifact/" + relative.lstrip("/")


def decision_map(live_result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(item.get("decision_id") or ""): item for item in live_result.get("decisions") or []}


def queue_row_map(queue: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = (queue.get("selected_rows") or []) + (queue.get("discarded_rows") or [])
    return {str(item.get("decision_id") or ""): item for item in rows}


def source_row_map(live_result: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (str(item.get("source_platform") or ""), str(item.get("source_product_id") or "")): item
        for item in live_result.get("sources") or []
    }


def first_reason(decision: dict[str, Any]) -> str:
    reasons = decision.get("reasons") or []
    if reasons:
        return str(reasons[0])
    gate = decision.get("exact_same_product_gate") or {}
    gate_reasons = gate.get("reasons") or []
    return str(gate_reasons[0]) if gate_reasons else ""


def risk_business_explanation(row: dict[str, Any]) -> dict[str, str]:
    risk_flags = [user_text(flag) for flag in row.get("risk_flags") or []]
    evidence = []
    if risk_flags:
        evidence.append("系统命中了：" + "、".join(risk_flags))
    if row.get("risk_level") == "high":
        evidence.append("来源标题或趋势词里出现了高风险关键词，需要人工确认真实类目和用途。")
    if row.get("match_reason"):
        evidence.append(f"同款校验依据：{row['match_reason']}")
    if not evidence:
        evidence.append("未发现明显风险词，但仍保留图片、价格和同款证据供人工复核。")

    if row.get("risk_level") == "high" or risk_flags:
        why = "标为高风险，是因为商品标题、趋势词或评分证据触发了 Koko 的风险规则，不能直接自动采集。"
        impact = "影响：该商品不会自动进入发布流程；只有 Amazon 来源、非 Temu reference_only、且用户确认通过的候选才会进入店小秘草稿队列。"
        action = "建议动作：核对英文标题、图片证据、1688 候选和类目；确认不是侵权、受限或错类商品后再点通过，否则选择不通过或待复核。"
    else:
        why = "当前未标为高风险，但 Koko 仍要求人工确认同款和价格证据。"
        impact = "影响：通过后只生成采集草稿，不会发布；未通过或待复核的行不会进入采集队列。"
        action = "建议动作：检查图片对比、候选标题和利润空间，确认无误后再通过。"
    return {
        "why_high_risk": why,
        "evidence_basis": "依据：" + " ".join(evidence),
        "impact": impact,
        "recommended_action": action,
    }


def candidate_decision_explanation(row: dict[str, Any]) -> str:
    if row.get("source_platform") == "temu":
        return "Temu 只作为趋势参考，不采集、不发布。"
    if row.get("eligible"):
        return "可确认采集：Koko 已判定 pass，且店小秘采集门禁已通过。"
    if row.get("decision") == "reject":
        return "已排除：Koko 当前证据不足或同款校验未通过，不会自动采集。"
    return "待人工复核：候选仅代表召回结果，未达到 pass 前不能进入店小秘采集队列。"


def eligibility(row: dict[str, Any]) -> tuple[bool, str]:
    if row.get("source_platform") != "amazon":
        return False, "Temu 只用于趋势参考，不能进入采集队列。"
    if row.get("listing_policy") == "reference_only":
        return False, "reference_only 行不能采集。"
    if row.get("decision") != "pass":
        return False, "Koko 判定不是 pass，不能进入采集队列。"
    if row.get("collection_eligibility") != "eligible":
        return False, "collection_eligibility 不是 eligible。"
    if row.get("queue_eligible") is not True:
        return False, "queue_eligible 不是 true。"
    if not row.get("product_url"):
        return False, "缺少 1688 product_url。"
    if row.get("publish_allowed") is True:
        return False, "发布权限必须保持关闭。"
    return True, "可由用户确认后进入店小秘采集队列；不会发布。"


def row_review_for(row_id: str, approval_state: dict[str, Any]) -> dict[str, Any]:
    row_reviews = approval_state.get("row_reviews") if isinstance(approval_state.get("row_reviews"), dict) else {}
    review = row_reviews.get(row_id) if isinstance(row_reviews.get(row_id), dict) else {}
    if review:
        action = review.get("action") if review.get("action") in {"approve", "reject", "review"} else "review"
        return {
            "action": action,
            "reason": str(review.get("reason") or "")[:240],
            "note": str(review.get("note") or "")[:500],
            "updated_at": str(review.get("updated_at") or approval_state.get("updated_at") or ""),
        }
    if row_id in set(approval_state.get("selected_ids") or []):
        return {"action": "approve", "reason": "", "note": "", "updated_at": str(approval_state.get("updated_at") or "")}
    return {"action": "review", "reason": "", "note": "", "updated_at": ""}


def normalize_manual_verdict(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"approve", "approved", "pass", "passed", "yes", "true"}:
        return "pass"
    if normalized in {"reject", "rejected", "fail", "failed", "no", "false"}:
        return "reject"
    return "pending"


def compliance_verdict_status(verdict: dict[str, Any] | None) -> str:
    verdict = verdict or {}
    checks = [
        normalize_manual_verdict(verdict.get("brand_logo")),
        normalize_manual_verdict(verdict.get("patent_design")),
        normalize_manual_verdict(verdict.get("eu_qualification")),
        normalize_manual_verdict(verdict.get("restricted_category")),
    ]
    if any(item == "reject" for item in checks):
        return "reject"
    if checks and all(item == "pass" for item in checks):
        return "pass"
    return "pending"


def manual_review_maps() -> dict[str, dict[Any, dict[str, Any]]]:
    image_payload = read_json(IMAGE_REVIEW_VERDICTS_PATH, {"verdicts": []})
    compliance_payload = read_json(COMPLIANCE_REVIEW_VERDICTS_PATH, {"verdicts": []})
    return {
        "image": {
            (str(item.get("source_product_id") or ""), str(item.get("supplier_candidate_id") or "")): dict(item)
            for item in image_payload.get("verdicts") or []
        },
        "compliance": {
            str(item.get("source_product_id") or ""): dict(item)
            for item in compliance_payload.get("verdicts") or []
        },
    }


def normalize_row(
    decision: dict[str, Any],
    queue_row: dict[str, Any] | None,
    approval_state: dict[str, Any],
    source_row: dict[str, Any] | None = None,
    manual_reviews: dict[str, dict[Any, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    queue_row = queue_row or {}
    source_row = source_row or {}
    gate = decision.get("exact_same_product_gate") or {}
    visual = decision.get("visual_evidence") or gate.get("visual_evidence") or {}
    risk_scan = decision.get("risk_scan") or {}
    metrics = decision.get("scoring_input_metrics") or {}
    pricing = decision.get("pricing") or {}
    source_platform = decision.get("source_platform") or queue_row.get("source_platform") or ""
    source_product_id = decision.get("source_product_id") or queue_row.get("source_product_id") or queue_row.get("asin") or ""
    supplier_candidate_id = decision.get("supplier_candidate_id") or queue_row.get("supplier_candidate_id") or ""
    manual_reviews = manual_reviews or {"image": {}, "compliance": {}}
    image_verdict = (manual_reviews.get("image") or {}).get((str(source_product_id), str(supplier_candidate_id)), {})
    compliance_verdict = (manual_reviews.get("compliance") or {}).get(str(source_product_id), {})
    source_title = queue_row.get("source_title") or risk_scan.get("title") or source_row.get("title") or ""
    amazon_price = queue_row.get("amazon_price") or metrics.get("price") or source_row.get("price") or ""
    supplier_price = queue_row.get("price_text") or queue_row.get("supplier_cost_price") or pricing.get("supplier_cost_price") or pricing.get("supplier_price") or ""
    source_image_download = visual.get("source_image_download") or {}
    supplier_image_download = visual.get("supplier_image_download") or {}
    row = {
        "id": str(decision.get("decision_id") or queue_row.get("decision_id") or ""),
        "source_platform": source_platform,
        "source_product_id": source_product_id,
        "asin": queue_row.get("asin") or decision.get("source_product_id") or "",
        "title": source_title or decision.get("source_product_id") or "",
        "title_zh": title_zh_summary(source_title or str(source_product_id), source_platform),
        "title_en": source_title,
        "source_title": source_title,
        "candidate_title": queue_row.get("candidate_title") or "",
        "supplier_candidate_id": supplier_candidate_id,
        "offer_id": supplier_candidate_id,
        "product_url": queue_row.get("product_url") or "",
        "source_url": source_url_for(source_platform, str(source_product_id), source_row),
        "amazon_source_url": source_url_for("amazon", str(source_product_id), source_row) if source_platform == "amazon" else "",
        "source_image_url": asset_url(source_image_download.get("local_path") or visual.get("source_image_ref") or source_row.get("image_url")),
        "source_image_full_url": asset_url(source_image_download.get("local_path")) or source_image_download.get("url") or visual.get("source_image_ref") or source_row.get("image_url") or "",
        "supplier_image_url": asset_url(supplier_image_download.get("local_path") or visual.get("supplier_image_ref")),
        "supplier_image_full_url": asset_url(supplier_image_download.get("local_path")) or supplier_image_download.get("url") or visual.get("supplier_image_ref") or "",
        "contact_sheet_url": asset_url(visual.get("contact_sheet_path")),
        "image_detail_url": "",
        "risk_detail_url": "",
        "decision": queue_row.get("decision") or decision.get("decision") or "",
        "visual_gate_status": visual.get("visual_gate_status") or gate.get("gate_status") or gate.get("status") or "",
        "match_reason": first_reason(decision),
        "risk_flags": decision.get("risk_flags") or [],
        "risk_level": risk_scan.get("risk_level") or "none",
        "risk_business_explanation": {},
        "price": supplier_price,
        "amazon_price": amazon_price,
        "amazon_price_currency": "USD",
        "supplier_price_currency": "CNY",
        "amazon_price_label": money_label(amazon_price, "USD"),
        "supplier_price_label": money_label(supplier_price, "CNY"),
        "margin": pricing.get("margin") or pricing.get("gross_margin") or "",
        "province": queue_row.get("supplier_origin_province") or queue_row.get("supplier_origin") or "",
        "listing_policy": decision.get("listing_policy") or queue_row.get("listing_policy") or "",
        "collection_eligibility": decision.get("collection_eligibility") or "",
        "queue_eligible": bool(decision.get("queue_eligible")),
        "publish_allowed": False,
        "requires_user_confirmation": bool(queue_row.get("requires_user_confirmation")),
        "candidate_rank": 0,
        "candidate_group_size": 1,
        "match_basis": "1688 图片召回候选；仍需人工核对标题、图片和规格是否同款。",
        "candidate_decision_explanation": "",
        "candidate_group_note": "",
        "same_product_verdict": normalize_manual_verdict(image_verdict.get("verdict")),
        "same_product_reviewed_at": str(image_verdict.get("reviewed_at") or ""),
        "compliance_verdict": compliance_verdict_status(compliance_verdict),
        "compliance_reviewed_at": str(compliance_verdict.get("reviewed_at") or ""),
        "manual_review_note": str(image_verdict.get("note") or compliance_verdict.get("note") or ""),
    }
    allowed, reason = eligibility(row)
    review = row_review_for(row["id"], approval_state)
    row["eligible"] = allowed
    row["disabled_reason"] = "" if allowed else reason
    row["review"] = review
    row["review_action"] = review["action"] if allowed else "review"
    row["review_label"] = user_text(row["review_action"] if row["review_action"] != "reject" else "reject_review")
    row["selected"] = row["review_action"] == "approve" and allowed
    row["collection_eligibility_label"] = "可采集" if allowed else reason
    row["risk_business_explanation"] = risk_business_explanation(row)
    row["labels"] = {
        "decision": user_text(row["decision"]),
        "listing_policy": user_text(row["listing_policy"]),
        "collection_eligibility": user_text("eligible" if allowed else (row["collection_eligibility"] or "not_eligible")),
        "risk_level": user_text(row["risk_level"]),
        "risk_flags": [user_text(flag) for flag in row["risk_flags"]],
        "visual_gate_status": user_text(row["visual_gate_status"]),
    }
    if row["id"]:
        row["image_detail_url"] = f"/detail/image/{row['id']}"
        row["risk_detail_url"] = f"/detail/risk/{row['id']}"
    return row


def build_review_rows(live_result: dict[str, Any], source_queue: dict[str, Any], approval_state: dict[str, Any]) -> list[dict[str, Any]]:
    qmap = queue_row_map(source_queue)
    smap = source_row_map(live_result)
    manual_reviews = manual_review_maps()
    rows = [
        normalize_row(
            item,
            qmap.get(str(item.get("decision_id") or "")),
            approval_state,
            smap.get((str(item.get("source_platform") or ""), str(item.get("source_product_id") or ""))),
            manual_reviews,
        )
        for item in live_result.get("decisions") or []
    ]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault((row["source_platform"], row["source_product_id"]), []).append(row)
    for group_rows in grouped.values():
        group_rows.sort(key=lambda row: (row["offer_id"] or row["id"]))
        group_size = len(group_rows)
        for index, row in enumerate(group_rows, start=1):
            row["candidate_rank"] = index
            row["candidate_group_size"] = group_size
            if row["source_platform"] == "amazon" and group_size > 1:
                row["candidate_group_note"] = (
                    f"一品多候选说明：同一个 Amazon 商品召回了 {group_size} 个 1688 同款候选；"
                    "它们只是候选排名，不是重复采集，最终只采用户确认通过的候选。"
                )
            elif row["source_platform"] == "amazon":
                row["candidate_group_note"] = "该 Amazon 商品当前只有 1 个 1688 候选；仍需用户确认后才采集。"
            else:
                row["candidate_group_note"] = "Temu 趋势参考不进入 1688 采集候选。"
            row["match_basis"] = (
                f"匹配依据：1688 图片召回第 {index} 位候选，结合候选标题、源商品图片、供应商图片和价格证据做人工确认。"
            )
            row["candidate_decision_explanation"] = candidate_decision_explanation(row)
    rows.sort(key=lambda row: (not row["eligible"], row["source_platform"], row["source_product_id"], row["candidate_rank"], row["offer_id"]))
    return rows


def build_source_lists(live_result: dict[str, Any]) -> dict[str, Any]:
    sources = live_result.get("sources") or []
    amazon = []
    temu = []
    for source in sources:
        platform = str(source.get("source_platform") or "")
        source_id = str(source.get("source_product_id") or "")
        item = {
            "source_platform": platform,
            "source_product_id": source_id,
            "title_zh": title_zh_summary(str(source.get("title") or source_id), platform),
            "title_en": str(source.get("title") or ""),
            "source_url": source_url_for(platform, source_id, source),
            "external_source_url": source_url_for(platform, source_id, source),
            "price_currency": "USD",
            "price_label": money_label(source.get("price"), "USD"),
            "listing_policy": source.get("listing_policy") or "",
            "collection_eligibility": source.get("collection_eligibility") or "",
            "monthly_sales": (source.get("source_metrics") or {}).get("monthly_sales"),
            "monthly_revenue": (source.get("source_metrics") or {}).get("monthly_revenue"),
            "rating": (source.get("source_metrics") or {}).get("rating"),
            "review_count": (source.get("source_metrics") or {}).get("review_count"),
        }
        if platform == "amazon":
            amazon.append(item)
        elif platform == "temu":
            item["listing_policy"] = "reference_only"
            item["collection_eligibility"] = "not_eligible"
            item["local_detail_url"] = "/detail/source/temu"
            temu.append(item)
    if not temu and isinstance(live_result.get("temu_call"), dict):
        call = live_result["temu_call"]
        snippets = ((call.get("redacted_shape") or {}).get("redacted_example_snippets") or {})
        product_id = str(snippets.get("ProductId") or "temu-reference")
        temu.append(
            {
                "source_platform": "temu",
                "source_product_id": product_id,
                "title_zh": title_zh_summary(str(snippets.get("ProductName") or product_id), "temu"),
                "title_en": str(snippets.get("ProductName") or ""),
                "source_url": str(snippets.get("product_url") or "https://example.invalid/redacted-temu-product"),
                "external_source_url": str(snippets.get("product_url") or "https://example.invalid/redacted-temu-product"),
                "local_detail_url": "/detail/source/temu",
                "price_currency": "USD",
                "price_label": money_label(snippets.get("Price"), "USD"),
                "listing_policy": "reference_only",
                "collection_eligibility": "not_eligible",
                "monthly_sales": snippets.get("MonthlySaleCount"),
                "monthly_revenue": snippets.get("MonthlySaleAmount"),
                "rating": snippets.get("Star"),
                "review_count": snippets.get("ReviewCount"),
            }
        )
    return {"amazon": amazon, "temu": temu}


def build_workflow_steps(rows: list[dict[str, Any]], live_result: dict[str, Any], source_queue: dict[str, Any], confirmed: dict[str, Any]) -> list[dict[str, str]]:
    selected_count = sum(1 for row in rows if row["selected"])
    queue_count = len(source_queue.get("selected_rows") or [])
    collect_status = confirmed.get("status") or live_result.get("live_collection_result") or ""
    steps = [
        ("task_parse", "运营任务解析", bool(live_result.get("source_task"))),
        ("amazon_discovery", "Amazon 机会发现", bool(live_result.get("amazon_sample_count") or live_result.get("amazon_attempts"))),
        ("temu_reference", "Temu 趋势参考", any(row["source_platform"] == "temu" for row in rows)),
        ("supplier_match", "1688 货源匹配", bool(live_result.get("supplier_candidates") or queue_count)),
        ("koko_scoring", "Koko 决策评分", bool(rows)),
        ("user_review", "用户审核确认", selected_count > 0),
        ("dianxiaomi_draft", "店小秘草稿采集", collect_status in {"queued", "draft_created", "blocked", "waiting_user_confirmation", "blocked_user_confirmation_required"}),
    ]
    current_assigned = False
    workflow = []
    for key, label, done in steps:
        if done:
            status = "已完成"
        elif not current_assigned:
            status = "当前步骤"
            current_assigned = True
        else:
            status = "未开始"
        workflow.append({"key": key, "label": label, "status": status})
    if rows and not any(row["eligible"] for row in rows):
        workflow[5]["status"] = "已阻断"
        workflow[6]["status"] = "未开始"
    return workflow


def build_collect_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    selected_count = sum(1 for row in rows if row["selected"] and row["eligible"])
    temu_reference_count = sum(1 for row in rows if row["source_platform"] == "temu" or row["listing_policy"] == "reference_only")
    review_count = sum(1 for row in rows if row["eligible"] and row["review_action"] == "review")
    rejected_count = sum(1 for row in rows if row["review_action"] == "reject")
    excluded_count = max(len(rows) - selected_count, 0)
    return {
        "selected_count": selected_count,
        "excluded_count": excluded_count,
        "temu_reference_only_count": temu_reference_count,
        "pending_review_count": review_count,
        "rejected_count": rejected_count,
        "message": "不会发布，只进入店小秘草稿/预确认队列。",
    }


def build_state() -> dict[str, Any]:
    live_result = read_json(LIVE_RESULT_PATH, {})
    source_queue = read_json(SOURCE_QUEUE_PATH, {})
    confirmed = read_json(CONFIRMED_RESULT_PATH, {})
    approval_state = read_json(APPROVAL_STATE_PATH, {"selected_ids": []})
    rows = build_review_rows(live_result, source_queue, approval_state)
    live_status = (
        (live_result.get("dianxiaomi_handoff") or {}).get("status")
        or live_result.get("live_collection_result")
        or confirmed.get("status")
        or "waiting_user_confirmation"
    )
    decision_counts: dict[str, int] = {}
    for row in rows:
        decision_counts[row["decision"]] = decision_counts.get(row["decision"], 0) + 1
    temu_reference_count = sum(1 for row in rows if row["source_platform"] == "temu" and row["listing_policy"] == "reference_only")
    summary = {
        "task_model": (live_result.get("source_task") or {}).get("model", ""),
        "task_category": (live_result.get("source_task") or {}).get("category", ""),
        "amazon_sample_count": live_result.get("amazon_sample_count", 0),
        "temu_reference_only_count": temu_reference_count,
        "temu_gate_note": "Temu 在 v1.0.0 只做趋势参考，不允许进入店小秘采集。",
        "supplier_candidate_count": len(live_result.get("supplier_candidates") or []),
        "decision_counts": decision_counts,
        "review_candidate_count": sum(1 for row in rows if row["eligible"]),
        "selected_count": sum(1 for row in rows if row["selected"]),
        "dianxiaomi_status": live_status,
        "dianxiaomi_status_label": user_text(live_status),
        "publish_attempted": False,
    }
    collect_summary = build_collect_summary(rows)
    workflow_confirmed = {**confirmed, "status": live_status}
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now_iso(),
        "safe_boundary": {
            "no_publish": True,
            "publish_attempted": False,
            "secret_values_printed": False,
            "default_collect_mode": "preconfirm_only",
        },
        "summary": summary,
        "workflow_steps": build_workflow_steps(rows, live_result, source_queue, workflow_confirmed),
        "collect_summary": collect_summary,
        "source_lists": build_source_lists(live_result),
        "detail_links": {
            "amazon_results": "/detail/source/amazon",
            "temu_results": "/detail/source/temu",
        },
        "user_text": USER_TEXT,
        "rows": rows,
        "approval_state": approval_state,
        "paths": {
            "approval_state": rel(APPROVAL_STATE_PATH),
            "selected_queue": rel(SELECTED_QUEUE_PATH),
            "collect_result": rel(COLLECT_RESULT_PATH),
            "image_review_verdicts": rel(IMAGE_REVIEW_VERDICTS_PATH),
            "compliance_review_verdicts": rel(COMPLIANCE_REVIEW_VERDICTS_PATH),
            "source_result": rel(LIVE_RESULT_PATH),
            "source_queue": rel(SOURCE_QUEUE_PATH),
        },
    }


def save_approval(selected_ids: list[str], row_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    state = build_state()
    rows_by_id = {row["id"]: row for row in state["rows"]}
    eligible_ids = {row_id for row_id, row in rows_by_id.items() if row["eligible"] and row["source_platform"] == "amazon"}
    incoming_reviews = row_reviews if isinstance(row_reviews, dict) else {}
    merged_reviews: dict[str, dict[str, str]] = {}
    selected_id_set = {str(row_id) for row_id in selected_ids}
    for row_id, row in rows_by_id.items():
        raw_review = incoming_reviews.get(row_id) if isinstance(incoming_reviews.get(row_id), dict) else {}
        action = raw_review.get("action")
        if action not in {"approve", "reject", "review"}:
            action = "approve" if row_id in selected_id_set else row.get("review_action") or "review"
        if action == "approve" and row_id not in eligible_ids:
            action = "review"
        merged_reviews[row_id] = {
            "action": action,
            "reason": str(raw_review.get("reason") or "")[:240],
            "note": str(raw_review.get("note") or "")[:500],
            "updated_at": now_iso(),
        }
    clean_ids = [row_id for row_id, review in merged_reviews.items() if review["action"] == "approve" and row_id in eligible_ids]
    ignored_ids = sorted(({str(row_id) for row_id in selected_ids} | set(incoming_reviews)) - set(clean_ids))
    payload = {
        "schema_version": APPROVAL_SCHEMA_VERSION,
        "updated_at": now_iso(),
        "selected_ids": clean_ids,
        "row_reviews": merged_reviews,
        "ignored_ids": ignored_ids,
        "publish_attempted": False,
        "secret_values_printed": False,
    }
    write_json(APPROVAL_STATE_PATH, payload)
    return payload


def build_selected_queue(selected_ids: list[str], row_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    approval = save_approval(selected_ids, row_reviews=row_reviews)
    source_queue = read_json(SOURCE_QUEUE_PATH, {})
    selected_id_set = set(approval["selected_ids"])
    queue = build_shared_review_selected_queue(
        source_queue=source_queue,
        selected_ids=selected_id_set,
        source_result_path=rel(LIVE_RESULT_PATH),
        source_queue_path=rel(SOURCE_QUEUE_PATH),
        approval=approval,
    )
    write_json(SELECTED_QUEUE_PATH, queue)
    return queue


def save_manual_verdicts(row_verdicts: dict[str, Any], reviewer: str = "webui") -> dict[str, Any]:
    state = build_state()
    rows_by_id = {str(row.get("id") or ""): row for row in state.get("rows") or []}
    image_payload = read_json(
        IMAGE_REVIEW_VERDICTS_PATH,
        {
            "schema_version": "koko_running.v1_0_0.manual_1688_image_review_verdicts.v1",
            "generated_from": rel(LIVE_RESULT_PATH),
            "verdicts": [],
        },
    )
    compliance_payload = read_json(
        COMPLIANCE_REVIEW_VERDICTS_PATH,
        {
            "schema_version": "koko_running.v1_0_0.compliance_manual_review_verdicts.v1",
            "generated_from": rel(LIVE_RESULT_PATH),
            "verdicts": [],
        },
    )
    image_by_key = {
        (str(item.get("source_product_id") or ""), str(item.get("supplier_candidate_id") or "")): dict(item)
        for item in image_payload.get("verdicts") or []
    }
    compliance_by_source = {
        str(item.get("source_product_id") or ""): dict(item)
        for item in compliance_payload.get("verdicts") or []
    }
    updated_at = now_iso()
    saved_image_count = 0
    saved_compliance_count = 0
    ignored_ids: list[str] = []

    for row_id, raw in row_verdicts.items():
        row = rows_by_id.get(str(row_id))
        if not row or row.get("source_platform") != "amazon":
            ignored_ids.append(str(row_id))
            continue
        verdict = raw if isinstance(raw, dict) else {"action": raw}
        same_product = normalize_manual_verdict(
            verdict.get("same_product_verdict") or verdict.get("image_verdict") or verdict.get("action")
        )
        compliance = normalize_manual_verdict(
            verdict.get("compliance_verdict") or verdict.get("compliance") or verdict.get("action")
        )
        note = str(verdict.get("note") or verdict.get("reason") or "")[:500]
        source_id = str(row.get("source_product_id") or "")
        supplier_id = str(row.get("supplier_candidate_id") or "")
        evidence_path = rel(row.get("contact_sheet_url", "").removeprefix("/artifact/") if row.get("contact_sheet_url") else "")

        if supplier_id and same_product != "pending":
            key = (source_id, supplier_id)
            current = image_by_key.get(key, {})
            image_by_key[key] = {
                **current,
                "source_product_id": source_id,
                "supplier_candidate_id": supplier_id,
                "verdict": same_product,
                "evidence_path": current.get("evidence_path") or evidence_path,
                "reviewer": str(reviewer or "webui")[:80],
                "reviewed_at": updated_at,
                "note": note,
            }
            saved_image_count += 1

        if compliance != "pending":
            current = compliance_by_source.get(source_id, {})
            compliance_by_source[source_id] = {
                **current,
                "source_product_id": source_id,
                "brand_logo": compliance,
                "patent_design": compliance,
                "eu_qualification": compliance,
                "restricted_category": compliance,
                "evidence_path": current.get("evidence_path") or evidence_path,
                "reviewer": str(reviewer or "webui")[:80],
                "reviewed_at": updated_at,
                "note": note,
            }
            saved_compliance_count += 1

    image_payload["verdicts"] = sorted(image_by_key.values(), key=lambda item: (str(item.get("source_product_id") or ""), str(item.get("supplier_candidate_id") or "")))
    compliance_payload["verdicts"] = sorted(compliance_by_source.values(), key=lambda item: str(item.get("source_product_id") or ""))
    write_json(IMAGE_REVIEW_VERDICTS_PATH, image_payload)
    write_json(COMPLIANCE_REVIEW_VERDICTS_PATH, compliance_payload)
    return {
        "status": "manual_verdicts_saved",
        "status_label": user_text("manual_verdicts_saved"),
        "saved_image_verdict_count": saved_image_count,
        "saved_compliance_verdict_count": saved_compliance_count,
        "ignored_ids": ignored_ids,
        "image_verdicts_path": rel(IMAGE_REVIEW_VERDICTS_PATH),
        "compliance_verdicts_path": rel(COMPLIANCE_REVIEW_VERDICTS_PATH),
        "next_step": "Run koko_v100_live_value_loop.py --replay-manual-review-only to recompute pass/review/reject and collection gate.",
        "publish_attempted": False,
        "collection_attempted": False,
    }


def run_collect(selected_ids: list[str], live: bool = False, row_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    queue = build_selected_queue(selected_ids, row_reviews=row_reviews)
    command = [
        sys.executable,
        str(SCENE6_SCRIPT_PATH),
        "--collection-queue",
        str(SELECTED_QUEUE_PATH),
        "--out",
        str(COLLECT_RESULT_PATH),
        "--report",
        str(OUT_DIR / "koko_review_collect_report.md"),
        "--command-log",
        "koko_review_webui_collect",
    ]
    if live:
        command.append("--user-confirmed")
    completed = subprocess.run(command, cwd=PACKAGE_DIR.parents[2], text=True, capture_output=True, check=False)
    result = read_json(COLLECT_RESULT_PATH, {})
    result.update(
        {
            "review_queue_path": rel(SELECTED_QUEUE_PATH),
            "review_selected_count": queue["selected_count"],
            "webui_collect_mode": "live_user_confirmed" if live else "preconfirm_only",
            "webui_collect_mode_label": user_text("live_user_confirmed" if live else "preconfirm_only"),
            "publish_attempted": False,
            "returncode": completed.returncode,
        }
    )
    write_json(COLLECT_RESULT_PATH, result)
    return result


__all__ = [
    "APPROVAL_STATE_PATH",
    "COLLECT_RESULT_PATH",
    "COMPLIANCE_REVIEW_VERDICTS_PATH",
    "IMAGE_REVIEW_VERDICTS_PATH",
    "LIVE_RESULT_PATH",
    "SELECTED_QUEUE_PATH",
    "SOURCE_QUEUE_PATH",
    "USER_TEXT",
    "build_selected_queue",
    "build_state",
    "eligibility",
    "normalize_manual_verdict",
    "normalize_row",
    "run_collect",
    "save_approval",
    "save_manual_verdicts",
]
