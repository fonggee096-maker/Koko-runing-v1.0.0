#!/usr/bin/env python3
"""Offline Koko Running v1.0.0 product value-loop dry run."""

from __future__ import annotations

import json
import re
import sys
from copy import deepcopy
from html import escape
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from koko_field_mapping_adapter import (  # noqa: E402
    normalize_1688_supplier_candidate,
    normalize_aliprice_reverse_lookup,
    normalize_amazon_source,
    normalize_temu_reference,
)
from koko_acceptance_gate import (  # noqa: E402
    acceptance_scenario_manifest,
    evaluate_acceptance_gate,
    load_acceptance_scenario,
    summarize_acceptance_gates,
)

OUT_DIR = HERE / "out"
CONTACT_SHEET_DIR = OUT_DIR / "contact_sheets"
RESULT_PATH = OUT_DIR / "koko_v100_value_loop_result.json"
REPORT_PATH = OUT_DIR / "koko_v100_value_loop_report.md"
RISK_KEYWORDS_PATH = HERE / "risk_exclusion_keywords.json"
TEMU_RULES_PATH = HERE / "temu_filter_rules.json"
PRICING_RULES_PATH = HERE / "pricing_rules.json"
FIELD_MAPPING_FIXTURE_PATH = HERE / "fixtures" / "field_mapping_samples.json"
ACCEPTANCE_SCENARIO_DIR = HERE / "acceptance_scenarios"
ACTIVE_ACCEPTANCE_SCENARIOS = [
    load_acceptance_scenario(ACCEPTANCE_SCENARIO_DIR / "user_test_20260613_high_threshold_selection.json")
]

CONTEXTUAL_REVIEW_RISK_KEYWORDS = {
    "adapter",
    "baby",
    "bottle",
    "bowl",
    "car seat",
    "child",
    "children",
    "container",
    "cup",
    "cutlery",
    "cutting board",
    "fan",
    "food storage",
    "fork",
    "game",
    "glass",
    "infant",
    "kid",
    "kitchen",
    "kitchenware",
    "knife",
    "light",
    "lunch box",
    "mug",
    "plate",
    "play",
    "remote",
    "spoon",
    "tableware",
    "toddler",
    "toy",
    "utensil",
    "water bottle",
    "wireless",
}

HARD_CONTEXT_PHRASES = {
    "baby safe",
    "child safe",
    "food grade",
    "food safe",
    "infant safe",
    "lead free",
    "non-toxic",
    "phthalate free",
    "remote control",
    "toy safety",
    "toddler safe",
}

PASS_BLOCKING_RISK_FLAGS = {
    "high_fba_fee_ratio",
    "low_monthly_revenue",
    "low_monthly_sales",
    "low_rating",
    "negative_potential_index",
    "non_fba_fulfillment",
}


def pass_blocking_risk_flags(risk_flags: list[str] | tuple[str, ...] | None) -> list[str]:
    return [flag for flag in list(risk_flags or []) if flag in PASS_BLOCKING_RISK_FLAGS]


def title_contains_keyword(normalized_title: str, keyword: str) -> bool:
    normalized_keyword = keyword.lower()
    if not normalized_keyword:
        return False
    if normalized_keyword[0].isalnum() and normalized_keyword[-1].isalnum():
        pattern = rf"(?<![a-z0-9]){re.escape(normalized_keyword)}(?![a-z0-9])"
        return re.search(pattern, normalized_title) is not None
    return normalized_keyword in normalized_title

IDENTITY_CHECK_FIELDS: tuple[tuple[str, str], ...] = (
    ("pack_count", "pack/count/bundle composition"),
    ("bundle_composition", "pack/count/bundle composition"),
    ("color_combination", "color combination"),
    ("shape_silhouette_structure", "shape/silhouette/structure"),
    ("closure_opening_mechanism", "closure/opening mechanism"),
    ("accessories_straps_components", "accessories/straps/components"),
    ("phone_window_layout_geometry", "phone-window/layout/geometry"),
    ("brand_logo_ip_risk", "brand/logo/IP risk"),
)

CRITICAL_IDENTITY_FIELDS = {
    "pack_count",
    "bundle_composition",
    "shape_silhouette_structure",
    "closure_opening_mechanism",
    "accessories_straps_components",
    "phone_window_layout_geometry",
}

VISUAL_CHECK_FIELDS: tuple[tuple[str, str], ...] = (
    ("pack_count", "pack/count"),
    ("color_combination", "color"),
    ("shape_silhouette_structure", "silhouette"),
    ("closure_opening_mechanism", "closure"),
    ("accessories_straps_components", "components"),
    ("phone_window_layout_geometry", "phone-window"),
)


def load_json_contract(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def scan_title_risk(title: str) -> dict[str, Any]:
    """Scan a listing title against the high-risk exclusion keyword contract."""
    risk_contract = load_json_contract(RISK_KEYWORDS_PATH)
    normalized_title = f" {title.lower()} "
    matches: list[dict[str, str]] = []
    contextual_matches: list[dict[str, str]] = []
    for category in risk_contract["categories"]:
        for keyword in category["keywords"]:
            normalized_keyword = keyword.lower()
            if not title_contains_keyword(normalized_title, normalized_keyword):
                continue
            match = {
                "keyword": keyword,
                "category": category["category_id"],
                "risk_level": category.get("risk_level", risk_contract["default_risk_level"]),
            }
            if (
                category["category_id"] == "implied_regulated_product_features"
                and normalized_keyword in CONTEXTUAL_REVIEW_RISK_KEYWORDS
                and normalized_keyword not in HARD_CONTEXT_PHRASES
            ):
                contextual_matches.append(match)
                continue
            matches.append(match)
    highest = "none"
    if any(match["risk_level"] == "high" for match in matches):
        highest = "high"
    elif matches:
        highest = matches[0]["risk_level"]
    return {
        "title": title,
        "matched": matches,
        "contextual_matches": contextual_matches,
        "risk_level": highest,
        "default_decision_effect": "review_or_reject" if matches else "allow_next_gate",
        "can_auto_pass": not matches,
    }


def calculate_pricing(supplier_price: float) -> dict[str, Any]:
    pricing_rules = load_json_contract(PRICING_RULES_PATH)
    min_multiplier, max_multiplier = pricing_rules["price_multiplier_range"]
    return {
        "source_supplier_platform": "1688",
        "supplier_price": supplier_price,
        "price_multiplier_range": [min_multiplier, max_multiplier],
        "suggested_price_min": round(supplier_price * min_multiplier, 2),
        "suggested_price_max": round(supplier_price * max_multiplier, 2),
        "currency_note": pricing_rules["currency_note"],
    }


def numeric(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def price_amount(price: Any) -> float:
    if isinstance(price, dict):
        return numeric(price.get("amount"))
    return numeric(price)


def score_amazon_listing_candidate(source: dict[str, Any]) -> dict[str, Any]:
    metrics = source.get("source_metrics") or {}
    price = price_amount(source.get("price"))
    monthly_sales = numeric(metrics.get("monthly_sales"))
    monthly_revenue = numeric(metrics.get("monthly_revenue"))
    rating = numeric(metrics.get("rating"))
    review_count = numeric(metrics.get("review_count"))
    fulfillment_method = str(metrics.get("fulfillment_method", "")).upper()
    fba_fee = numeric(metrics.get("fba_fee"))
    category_major = str(metrics.get("category_major", ""))
    category_leaf = str(metrics.get("category_leaf", ""))
    has_aplus = bool(metrics.get("has_aplus"))
    potential_index = numeric(metrics.get("potential_index"), default=-100.0)

    breakdown: dict[str, Any] = {
        "metrics_source": "source_metrics",
        "monthly_sales": 15 if monthly_sales >= 1000 else 8 if monthly_sales >= 100 else 0,
        "monthly_revenue": 12 if monthly_revenue >= 10000 else 6 if monthly_revenue >= 2000 else 0,
        "rating": 12 if rating >= 4.3 else 6 if rating >= 3.8 else -12,
        "review_count": 8 if review_count >= 100 else 4 if review_count >= 20 else 0,
        "fulfillment_method": 8 if fulfillment_method == "FBA" else 2 if fulfillment_method else 0,
        "fba_fee": 6 if price and fba_fee / price <= 0.35 else -8 if price and fba_fee / price > 0.5 else 2,
        "category_fit": 8
        if any(term in f"{category_major} {category_leaf}".lower() for term in ("sports", "running", "outdoor"))
        else 2,
        "price": 8 if 10 <= price <= 40 else 3 if 5 <= price <= 80 else -5,
        "has_aplus": 5 if has_aplus else 0,
        "potential_index": 18 if potential_index >= 50 else 8 if potential_index >= 0 else -25,
    }
    risk_flags: list[str] = []
    reasons: list[str] = []
    if monthly_sales < 100:
        risk_flags.append("low_monthly_sales")
        reasons.append("月销量不足，需求验证偏弱。")
    else:
        reasons.append(f"Amazon 月销量 {int(monthly_sales)}，需求验证较充分。")
    if monthly_revenue < 2000:
        risk_flags.append("low_monthly_revenue")
    if rating < 3.8:
        risk_flags.append("low_rating")
        reasons.append(f"评分 {rating:.1f} 偏低，存在品质或体验风险。")
    elif rating >= 4.3:
        reasons.append(f"评分 {rating:.1f}，用户反馈健康。")
    if review_count < 20:
        risk_flags.append("thin_review_base")
    if fulfillment_method != "FBA":
        risk_flags.append("non_fba_fulfillment")
    if price and fba_fee / price > 0.5:
        risk_flags.append("high_fba_fee_ratio")
        reasons.append("FBA 费用占售价过高，利润空间需复核。")
    if potential_index < 0:
        risk_flags.append("negative_potential_index")
        reasons.append("产品潜力指数为负，不能自动通过。")
    elif potential_index >= 50:
        reasons.append(f"产品潜力指数 {potential_index:g}，具备继续采集价值。")
    if not has_aplus:
        risk_flags.append("missing_aplus")
    if breakdown["category_fit"] < 8:
        risk_flags.append("category_fit_unclear")

    score = max(0, min(100, int(round(sum(value for value in breakdown.values() if isinstance(value, int))))))
    return {
        "score": score,
        "score_breakdown": breakdown,
        "risk_flags": risk_flags,
        "reasons": reasons,
        "input_metrics": {
            "monthly_sales": monthly_sales,
            "monthly_revenue": monthly_revenue,
            "rating": rating,
            "review_count": review_count,
            "fulfillment_method": fulfillment_method,
            "fba_fee": fba_fee,
            "category_major": category_major,
            "category_leaf": category_leaf,
            "price": price,
            "has_aplus": has_aplus,
            "potential_index": potential_index,
        },
    }


def score_temu_trend_reference(source: dict[str, Any]) -> dict[str, Any]:
    metrics = source.get("trend_metrics") or {}
    price = price_amount(source.get("price"))
    monthly_sales = numeric(metrics.get("monthly_sales"))
    monthly_revenue = numeric(metrics.get("monthly_revenue"))
    monthly_growth = numeric(metrics.get("monthly_sales_growth"))
    cumulative_sales = numeric(metrics.get("cumulative_sales"))
    managed_type = str(metrics.get("managed_type", ""))
    rating = numeric(metrics.get("rating"))
    review_count = numeric(metrics.get("review_count"))
    bsr_category = metrics.get("bsr_category")
    department = metrics.get("department")
    category_text = json.dumps({"bsr_category": bsr_category, "department": department}, ensure_ascii=False).lower()

    breakdown: dict[str, Any] = {
        "metrics_source": "trend_metrics",
        "monthly_sales": 18 if monthly_sales >= 1000 else 8 if monthly_sales >= 100 else 0,
        "monthly_revenue": 12 if monthly_revenue >= 10000 else 6 if monthly_revenue >= 1000 else 0,
        "monthly_sales_growth": 10 if monthly_growth > 0.1 else 5 if monthly_growth >= 0 else -5,
        "cumulative_sales": 10 if cumulative_sales >= 10000 else 5 if cumulative_sales >= 1000 else 0,
        "managed_type": 8 if managed_type in {"全托管", "半托管", "full_managed", "semi_managed"} else 0,
        "rating": 10 if rating >= 4.3 else 5 if rating >= 3.8 else -10,
        "review_count": 6 if review_count >= 100 else 3 if review_count >= 20 else 0,
        "category_fit": 8 if any(term in category_text for term in ("sports", "running", "belt")) else 2,
        "price": 8 if 2 <= price <= 30 else 3 if price <= 60 else -5,
    }
    risk_flags: list[str] = ["temu_reference_only"]
    reasons = [
        f"Temu 月销量 {int(monthly_sales)}、累计销量 {int(cumulative_sales)}，可用于趋势参考。",
        "Temu 在 v1.0.0 只能作为趋势参考，不能进入店小秘采集队列。",
    ]
    if rating < 3.8:
        risk_flags.append("low_rating")
        reasons.append(f"评分 {rating:.1f} 偏低，仅能人工复核趋势。")
    if review_count < 20:
        risk_flags.append("thin_review_base")
    if monthly_growth < 0:
        risk_flags.append("negative_sales_growth")
    score = max(0, min(100, int(round(sum(value for value in breakdown.values() if isinstance(value, int))))))
    return {
        "score": score,
        "score_breakdown": breakdown,
        "risk_flags": risk_flags,
        "reasons": reasons,
        "input_metrics": {
            "monthly_sales": monthly_sales,
            "monthly_revenue": monthly_revenue,
            "monthly_sales_growth": monthly_growth,
            "cumulative_sales": cumulative_sales,
            "managed_type": managed_type,
            "rating": rating,
            "review_count": review_count,
            "bsr_category": bsr_category,
            "department": department,
            "price": price,
        },
    }


def fixture_data() -> dict[str, Any]:
    return {
        "amazon_candidate": {
            "source_product_id": "amazon-run-v100-001",
            "source_platform": "amazon",
            "title": "Reflective running waist belt with phone pocket",
            "image_url": "https://example.invalid/koko/amazon-running-belt.jpg",
            "product_url": "https://example.invalid/koko/amazon-running-belt",
            "price": {"amount": 24.99, "currency": "USD"},
            "category": "Running Gear",
            "identity_fingerprint": {
                "product_type": "running waist belt phone holder",
                "pack_count": 1,
                "bundle_composition": "single running waist belt with integrated phone pocket",
                "color_combination": "black body with silver reflective strip",
                "shape_silhouette_structure": "slim horizontal waist belt, centered phone pocket, side elastic belt wings",
                "closure_opening_mechanism": "top zipper phone-pocket opening plus waist buckle",
                "accessories_straps_components": "adjustable waist strap, buckle, no detachable lanyard, no armband",
                "phone_window_layout_geometry": "opaque front pocket, horizontal rectangular phone compartment, no clear touch window",
                "brand_logo_ip_risk": "fixture private label text only; no visible third-party IP",
            },
            "source_metrics": {
                "monthly_sales": 55650,
                "monthly_revenue": 1612180.5,
                "rating": 4.6,
                "review_count": 16198,
                "fulfillment_method": "FBA",
                "fba_fee": 7.18,
                "category_major": "Sports & Outdoors",
                "category_leaf": "Running Gear",
                "has_aplus": True,
                "potential_index": 82,
            },
            "evidence": {"source": "fixture", "mode": "offline"},
        },
        "temu_reference": {
            "source_product_id": "temu-run-v100-001",
            "source_platform": "temu",
            "title": "Trend sample reflective running pouch",
            "image_url": "https://example.invalid/koko/temu-reference-pouch.jpg",
            "product_url": "https://example.invalid/koko/temu-reference-pouch",
            "price": {"amount": 4.99, "currency": "USD"},
            "category": "Running Gear",
            "trend_metrics": {
                "monthly_sales": 12728,
                "monthly_revenue": 21764.88,
                "monthly_sales_growth": 0.0,
                "cumulative_sales": 81000,
                "managed_type": "半托管",
                "rating": 4.7,
                "review_count": 163,
                "bsr_category": [{"Name": "Running Belts", "NodeId": "koko-fixture-bsr"}],
                "department": {"Name": "Sports & Outdoors", "NodeId": "koko-fixture-dept"},
            },
            "days_since_listing": 24,
            "shop_type": "full_managed",
            "weekly_sales": 18,
            "total_sales": 26,
            "qualification_flags": {
                "has_electrical_or_battery_risk": False,
                "has_maternal_baby_risk": False,
                "has_size_complexity_apparel_return_risk": False,
                "is_functional_use_case_product": True,
                "is_pure_aesthetic_product": False,
            },
            "evidence": {"source": "fixture", "mode": "offline"},
        },
        "aliprice_reverse_lookup": {
            "live_network_called": False,
            "source_platform": "temu",
            "tool": "aliprice_image_reverse_lookup",
            "query_source_product_id": "temu-run-v100-001",
            "amazon_exact_match": {
                "source_product_id": "amazon-run-v100-001",
                "source_platform": "amazon",
                "match_type": "exact_fixture",
                "match_confidence": 0.96,
            },
        },
        "mcp_recall": {
            "server": "koko_1688_image_search",
            "tool": "search_1688_by_image",
            "live_network_called": False,
            "result": {
                "status": "completed",
                "query_mode": "1688_image_search",
                "source_image": {
                    "type": "url",
                    "value_redacted": "https://example.invalid/koko/amazon-running-belt.jpg",
                },
                "candidate_count": 1,
                "candidates": [
                    {
                        "rank": 1,
                        "offer_id": "1688-koko-run-v100-001",
                        "product_url": "https://detail.1688.com/offer/1688-koko-run-v100-001.html",
                        "image_url": "https://example.invalid/koko/1688-running-belt.jpg",
                        "title": "Reflective sport waist pack phone holder",
                        "price": 20,
                        "moq": 2,
                        "province": "广东",
                        "city": "深圳",
                        "company_name": "Koko Fixture Factory",
                        "shop_url": "https://example.invalid/koko/factory",
                        "evidence_source": "1688_image_search",
                    }
                ],
                "blocker": None,
                "warnings": [],
            },
        },
    }


def load_field_mapping_fixtures() -> dict[str, Any]:
    return load_json_contract(FIELD_MAPPING_FIXTURE_PATH)


def normalized_field_mapping_records() -> dict[str, Any]:
    samples = load_field_mapping_fixtures()
    amazon_source = normalize_amazon_source(samples["amazon_raw_english"])
    amazon_source["identity_fingerprint"] = samples["amazon_raw_english"]["identity_fingerprint"]
    amazon_source_chinese = normalize_amazon_source(samples["amazon_raw_chinese_keys"])
    amazon_source_chinese["identity_fingerprint"] = samples["amazon_raw_chinese_keys"]["identity_fingerprint"]
    supplier_candidate = normalize_1688_supplier_candidate(samples["supplier_1688_raw"])
    supplier_candidate["identity_fingerprint"] = samples["supplier_1688_raw"]["identity_fingerprint"]
    return {
        "amazon_source": amazon_source,
        "amazon_source_chinese_keys": amazon_source_chinese,
        "temu_reference": normalize_temu_reference(samples["temu_raw_reference"]),
        "aliprice_cross_validation": normalize_aliprice_reverse_lookup(samples["aliprice_reverse_lookup_match"]),
        "supplier_candidate": supplier_candidate,
    }


def normalized_supplier_fixture(samples: dict[str, Any], fixture_key: str) -> dict[str, Any]:
    supplier = normalize_1688_supplier_candidate(samples[fixture_key])
    supplier["offer_id"] = supplier["supplier_candidate_id"]
    supplier["identity_fingerprint"] = samples[fixture_key]["identity_fingerprint"]
    supplier["exact_gate_fixture_key"] = fixture_key
    return supplier


def apply_listing_policy(source: dict[str, Any]) -> dict[str, Any]:
    normalized = deepcopy(source)
    platform = normalized.get("source_platform")
    if platform == "amazon":
        normalized["source_role"] = "listing_candidate"
        normalized["listing_policy"] = "listing_candidate"
        normalized["collection_eligibility"] = "eligible"
        normalized["listing_allowed"] = True
    elif platform == "temu":
        normalized["source_role"] = "trend_reference"
        normalized["listing_policy"] = "reference_only"
        normalized["collection_eligibility"] = "not_eligible"
        normalized["listing_allowed"] = False
    else:
        normalized["source_role"] = "unknown"
        normalized["listing_policy"] = "blocked"
        normalized["collection_eligibility"] = "blocked"
        normalized["listing_allowed"] = False
    return normalized


def evaluate_temu_filter(product: dict[str, Any]) -> dict[str, Any]:
    rules_contract = load_json_contract(TEMU_RULES_PATH)
    common = rules_contract["common_requirements"]
    flags = product.get("qualification_flags") or {}
    common_failures = []
    if product.get("shop_type") != common["shop_type"]:
        common_failures.append("shop_type must be full_managed.")
    for flag_name, expected in common["qualification_flags"].items():
        if flags.get(flag_name) is not expected:
            common_failures.append(f"{flag_name} must be {expected}.")
    matched_rules = []
    days = product.get("days_since_listing")
    weekly_sales = product.get("weekly_sales", 0)
    total_sales = product.get("total_sales", 0)
    for rule in rules_contract["rules"]:
        age = rule["listing_age_days"]
        min_days = age.get("min_exclusive")
        max_days = age.get("max_inclusive")
        age_ok = (min_days is None or days > min_days) and (max_days is None or days <= max_days)
        weekly_ok = weekly_sales >= rule["sales_gate"].get("weekly_sales_min", 0)
        if "weekly_sales_max_exclusive" in rule["sales_gate"]:
            weekly_ok = weekly_ok and weekly_sales < rule["sales_gate"]["weekly_sales_max_exclusive"]
        total_ok = total_sales >= rule["sales_gate"].get("total_sales_min", 10**12)
        if age_ok and (weekly_ok or total_ok):
            matched_rules.append(rule["rule_id"])
    passed = not common_failures and bool(matched_rules)
    return {
        "source_platform": "temu",
        "listing_policy": "reference_only",
        "collection_eligibility": "not_eligible",
        "matched_rules": matched_rules,
        "passed_filter": passed,
        "common_failures": common_failures,
        "decision_effect": "reference_only" if passed else "review_or_blocked",
    }


def reverse_lookup_temu_to_amazon(temu_product: dict[str, Any], lookup_fixture: dict[str, Any]) -> dict[str, Any]:
    if lookup_fixture.get("amazon_exact_match"):
        return {
            "status": "matched",
            "source_platform": "temu",
            "listing_policy": "reference_only",
            "collection_target_platform": "amazon",
            "amazon_candidate_id": lookup_fixture["amazon_exact_match"]["source_product_id"],
            "live_network_called": False,
        }
    return {
        "status": "blocked",
        "source_platform": "temu",
        "listing_policy": "reference_only",
        "collection_target_platform": "",
        "amazon_candidate_id": "",
        "reason": "No Amazon same-product fixture was found from Aliprice reverse lookup.",
        "live_network_called": False,
    }


def identity_value(value: Any) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return str(value)
    return " ".join(str(value or "").lower().replace("-", " ").split())


def identity_values_match(field: str, source_normalized: str, supplier_normalized: str) -> bool:
    if source_normalized == supplier_normalized:
        return True
    if field == "brand_logo_ip_risk":
        no_third_party = "no visible third party ip"
        return no_third_party in source_normalized and no_third_party in supplier_normalized
    return False


def contact_sheet_filename(source: dict[str, Any], supplier: dict[str, Any] | None) -> str:
    supplier_id = supplier.get("offer_id") if supplier else "no-supplier"
    raw_name = f"{source.get('source_product_id', 'unknown')}_{supplier_id}".replace("/", "_")
    safe_name = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in raw_name)
    return f"{safe_name}.svg"


def visual_gate_status_for_exact_gate(source: dict[str, Any], gate: dict[str, Any]) -> str:
    if source.get("source_platform") != "amazon":
        return "reference_only"
    if gate.get("gate_status") == "pass" and gate.get("exact_match") is True:
        return "pass"
    if gate.get("gate_status") == "review":
        return "review"
    return "reject"


def build_visual_evidence(source: dict[str, Any], supplier: dict[str, Any] | None, gate: dict[str, Any]) -> dict[str, Any]:
    status = visual_gate_status_for_exact_gate(source, gate)
    if source.get("source_platform") == "amazon" and supplier:
        contact_sheet_path = CONTACT_SHEET_DIR / contact_sheet_filename(source, supplier)
    elif source.get("source_platform") == "temu" and supplier:
        contact_sheet_path = CONTACT_SHEET_DIR / contact_sheet_filename(source, supplier)
    else:
        contact_sheet_path = CONTACT_SHEET_DIR / contact_sheet_filename(source, supplier)

    source_identity = source.get("identity_fingerprint") or {}
    supplier_identity = (supplier or {}).get("identity_fingerprint") or {}
    visual_checks: list[dict[str, Any]] = []
    visual_mismatch_reasons: list[str] = []
    for field, label in VISUAL_CHECK_FIELDS:
        source_value = source_identity.get(field)
        supplier_value = supplier_identity.get(field)
        source_normalized = identity_value(source_value)
        supplier_normalized = identity_value(supplier_value)
        if source.get("source_platform") != "amazon":
            check_status = "not_applicable"
        elif not source_normalized or not supplier_normalized:
            check_status = "missing"
        elif identity_values_match(field, source_normalized, supplier_normalized):
            check_status = "pass"
        else:
            check_status = "fail"
            visual_mismatch_reasons.append(f"{label} visual conflict: source `{source_value}` vs supplier `{supplier_value}`.")
        visual_checks.append(
            {
                "field": field,
                "label": label,
                "status": check_status,
                "source_value": source_value,
                "supplier_value": supplier_value,
            }
        )

    if source.get("source_platform") == "temu":
        visual_mismatch_reasons = ["Temu visual evidence is reference_only and cannot enter queue."]
    elif not visual_mismatch_reasons and status == "pass":
        visual_mismatch_reasons = []
    elif not visual_mismatch_reasons:
        visual_mismatch_reasons = gate.get("mismatch_reasons") or ["Visual evidence is incomplete."]

    return {
        "source_image_ref": f"fixture://local-placeholder/{source.get('source_product_id')}/source",
        "supplier_image_ref": f"fixture://local-placeholder/{supplier.get('offer_id') if supplier else 'no-supplier'}/supplier",
        "contact_sheet_path": str(contact_sheet_path.relative_to(HERE)),
        "visual_checks": visual_checks,
        "visual_mismatch_reasons": visual_mismatch_reasons,
        "visual_gate_status": status,
        "evidence_mode": "offline_fixture_placeholder",
        "no_live_image_fetch": True,
    }


def render_contact_sheet_svg(decision: dict[str, Any], source: dict[str, Any], supplier: dict[str, Any] | None) -> str:
    visual = decision["visual_evidence"]
    mismatch_lines = visual["visual_mismatch_reasons"] or ["none"]
    source_identity = source.get("identity_fingerprint") or {}
    supplier_identity = (supplier or {}).get("identity_fingerprint") or {}

    def text_rows(items: list[str], x: int, y: int, line_height: int = 20) -> list[str]:
        rows = []
        for index, item in enumerate(items):
            rows.append(f'<text x="{x}" y="{y + index * line_height}" class="small">{escape(str(item))}</text>')
        return rows

    source_rows = [
        f"Image ref: {visual['source_image_ref']}",
        f"Type: {source_identity.get('product_type', 'unknown')}",
        f"Shape: {source_identity.get('shape_silhouette_structure', 'unknown')}",
        f"Closure: {source_identity.get('closure_opening_mechanism', 'unknown')}",
        f"Phone window: {source_identity.get('phone_window_layout_geometry', 'unknown')}",
    ]
    supplier_rows = [
        f"Image ref: {visual['supplier_image_ref']}",
        f"Type: {supplier_identity.get('product_type', 'unknown')}",
        f"Shape: {supplier_identity.get('shape_silhouette_structure', 'unknown')}",
        f"Closure: {supplier_identity.get('closure_opening_mechanism', 'unknown')}",
        f"Phone window: {supplier_identity.get('phone_window_layout_geometry', 'unknown')}",
    ]
    check_rows = [
        f"{item['label']}: {item['status']}" for item in visual["visual_checks"]
    ]
    mismatch_rows = mismatch_lines[:6]
    status_color = {"pass": "#127a3a", "review": "#8a5a00", "reject": "#b3261e", "reference_only": "#4b5563"}.get(
        visual["visual_gate_status"], "#4b5563"
    )
    source_shape = '<rect x="82" y="150" width="260" height="56" rx="12" fill="#111827"/><rect x="160" y="164" width="105" height="28" rx="6" fill="#d1d5db"/><rect x="98" y="172" width="52" height="12" fill="#9ca3af"/><rect x="276" y="172" width="52" height="12" fill="#9ca3af"/>'
    supplier_shape = source_shape.replace('x="82"', 'x="542"', 1).replace('x="160"', 'x="620"', 1).replace('x="98"', 'x="558"', 1).replace('x="276"', 'x="736"', 1)
    if visual["visual_gate_status"] == "reject":
        supplier_shape = '<rect x="610" y="126" width="120" height="178" rx="12" fill="#111827"/><rect x="628" y="146" width="84" height="116" rx="8" fill="#e5e7eb"/><line x1="670" y1="304" x2="670" y2="344" stroke="#374151" stroke-width="8"/>'
    elif visual["visual_gate_status"] == "reference_only":
        supplier_shape = '<rect x="560" y="150" width="220" height="70" rx="14" fill="#374151"/><text x="590" y="192" class="shape-label">reference only</text>'
    svg_lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="980" height="760" viewBox="0 0 980 760">',
        "<style>",
        "text{font-family:Arial,Helvetica,sans-serif;fill:#111827}.title{font-size:22px;font-weight:700}.label{font-size:16px;font-weight:700}.small{font-size:12px}.shape-label{font-size:14px;fill:#f9fafb}.panel{fill:#f9fafb;stroke:#d1d5db}.badge{fill:#ffffff;stroke-width:2}",
        "</style>",
        '<rect width="980" height="760" fill="#ffffff"/>',
        f'<text x="32" y="42" class="title">Koko visual evidence contact sheet: {escape(decision["source_product_id"])}</text>',
        f'<rect x="32" y="58" width="240" height="34" rx="6" class="badge" stroke="{status_color}"/>',
        f'<text x="46" y="81" class="label" fill="{status_color}">visual gate: {escape(visual["visual_gate_status"])}</text>',
        f'<text x="292" y="81" class="small">supplier: {escape(decision["supplier_candidate_id"] or "none")}</text>',
        '<rect x="32" y="110" width="424" height="260" rx="8" class="panel"/>',
        '<rect x="512" y="110" width="424" height="260" rx="8" class="panel"/>',
        '<text x="52" y="136" class="label">Amazon/source fixture placeholder</text>',
        '<text x="532" y="136" class="label">1688/supplier fixture placeholder</text>',
        source_shape,
        supplier_shape,
        *text_rows(source_rows, 52, 250),
        *text_rows(supplier_rows, 532, 250),
        '<rect x="32" y="398" width="424" height="200" rx="8" class="panel"/>',
        '<rect x="512" y="398" width="424" height="200" rx="8" class="panel"/>',
        '<text x="52" y="426" class="label">Visual checks</text>',
        '<text x="532" y="426" class="label">Mismatch / audit reasons</text>',
        *text_rows(check_rows, 52, 456),
        *text_rows(mismatch_rows, 532, 456),
        '<text x="32" y="642" class="small">Offline audit evidence only. This SVG uses local fixture placeholders and does not prove live image fetch or live collection.</text>',
        '<text x="32" y="666" class="small">Queue binding: Amazon requires visual_gate_status=pass plus exact same-product gate pass; Temu remains reference_only.</text>',
        "</svg>",
    ]
    return "\n".join(svg_lines) + "\n"


def write_contact_sheets(decisions: list[dict[str, Any]], sources: dict[str, dict[str, Any]], suppliers: dict[str, dict[str, Any]]) -> None:
    CONTACT_SHEET_DIR.mkdir(parents=True, exist_ok=True)
    for decision in decisions:
        visual = decision.get("visual_evidence") or {}
        contact_path = HERE / visual.get("contact_sheet_path", "")
        source_id = decision["source_product_id"].split("-1688-")[0].split("-673765443659")[0]
        source = sources.get(decision["source_product_id"]) or sources.get(source_id) or {}
        supplier = suppliers.get(decision["supplier_candidate_id"])
        contact_path.write_text(render_contact_sheet_svg(decision, source, supplier), encoding="utf-8")


def exact_same_product_gate(source: dict[str, Any], supplier: dict[str, Any] | None) -> dict[str, Any]:
    if not supplier:
        return {
            "status": "reject",
            "gate_status": "reject",
            "exact_match": False,
            "score": 0.0,
            "confidence": 0.0,
            "identity_checks": [],
            "mismatch_reasons": ["No 1688 recall candidate is available."],
            "decision_effect": "reject_required",
            "reasons": ["No 1688 recall candidate is available."],
        }

    source_identity = source.get("identity_fingerprint") or {}
    supplier_identity = supplier.get("identity_fingerprint") or {}
    identity_checks: list[dict[str, Any]] = []
    mismatch_reasons: list[str] = []
    missing_reasons: list[str] = []
    passed = 0
    failed_critical = 0
    for field, check_name in IDENTITY_CHECK_FIELDS:
        source_value = source_identity.get(field)
        supplier_value = supplier_identity.get(field)
        source_normalized = identity_value(source_value)
        supplier_normalized = identity_value(supplier_value)
        if not source_normalized or not supplier_normalized:
            status = "missing"
            missing_reasons.append(f"{check_name} evidence is incomplete.")
        elif identity_values_match(field, source_normalized, supplier_normalized):
            status = "pass"
            passed += 1
        else:
            status = "fail"
            reason = f"{check_name} conflict: source `{source_value}` vs supplier `{supplier_value}`."
            mismatch_reasons.append(reason)
            if field in CRITICAL_IDENTITY_FIELDS:
                failed_critical += 1
        identity_checks.append(
            {
                "field": field,
                "check": check_name,
                "status": status,
                "source_value": source_value,
                "supplier_value": supplier_value,
            }
        )

    score = round(passed / len(IDENTITY_CHECK_FIELDS), 3)
    exact_match = passed == len(IDENTITY_CHECK_FIELDS) and not mismatch_reasons and not missing_reasons
    if exact_match:
        status = "pass"
    elif mismatch_reasons and (failed_critical >= 1):
        status = "reject"
    elif mismatch_reasons or missing_reasons:
        status = "review"
    else:
        status = "reject"
    if status == "pass":
        decision_effect = "pass_allowed"
    elif status == "review":
        decision_effect = "review_required"
    else:
        decision_effect = "reject_required"
    reasons = (
        ["All offline identity checks match; supplier can be treated as the same product in dry-run."]
        if status == "pass"
        else [
            "Same product type is not enough for collection; exact identity evidence has conflicts.",
            *(mismatch_reasons or missing_reasons),
        ]
    )
    return {
        "status": status,
        "gate_status": status,
        "exact_match": exact_match,
        "score": score,
        "confidence": score,
        "identity_checks": identity_checks,
        "mismatch_reasons": mismatch_reasons,
        "decision_effect": decision_effect,
        "reasons": reasons,
    }


def decide(source: dict[str, Any], supplier: dict[str, Any] | None = None) -> dict[str, Any]:
    normalized = apply_listing_policy(source)
    score = (
        score_amazon_listing_candidate(normalized)
        if normalized["source_platform"] == "amazon"
        else score_temu_trend_reference(normalized)
        if normalized["source_platform"] == "temu"
        else {"score": 0, "score_breakdown": {}, "risk_flags": ["unknown_source_platform"], "reasons": [], "input_metrics": {}}
    )
    risk_scan = scan_title_risk(normalized.get("title", ""))
    gate = exact_same_product_gate(normalized, supplier) if normalized["source_platform"] == "amazon" else {
        "status": "not_applicable",
        "gate_status": "not_applicable",
        "exact_match": False,
        "score": 0.0,
        "confidence": 0.0,
        "identity_checks": [],
        "mismatch_reasons": [],
        "decision_effect": "reference_only",
        "reasons": ["Temu is reference-only and cannot run toward queue eligibility."],
    }
    visual_evidence = build_visual_evidence(normalized, supplier, gate)
    gate["visual_evidence"] = visual_evidence
    pricing = calculate_pricing(float(supplier["price"])) if supplier else None
    decision = {
        "decision_id": f"decision-{normalized['source_product_id']}",
        "source_product_id": normalized["source_product_id"],
        "source_platform": normalized["source_platform"],
        "supplier_candidate_id": supplier.get("offer_id") if supplier else "",
        "listing_policy": normalized["listing_policy"],
        "listing_allowed": normalized["listing_allowed"],
        "collection_eligibility": normalized["collection_eligibility"],
        "risk_scan": risk_scan,
        "score": score["score"],
        "score_breakdown": score["score_breakdown"],
        "scoring_input_metrics": score["input_metrics"],
        "risk_flags": score["risk_flags"],
        "exact_same_product_gate": gate,
        "visual_evidence": visual_evidence,
        "pricing": pricing,
        "decision": "blocked",
        "reasons": [],
        "next_action": "collect_more_evidence",
        "queue_eligible": False,
        "operational_judgment": "人工复核",
    }
    decision["acceptance_gates"] = {}
    if normalized["source_platform"] == "amazon":
        for scenario in ACTIVE_ACCEPTANCE_SCENARIOS:
            scenario_gate = evaluate_acceptance_gate(
                source=normalized,
                supplier=supplier,
                decision={"exact_same_product_gate": gate, "pricing": pricing or {}},
                scenario=scenario,
                context={
                    "visual_ip_logo_patent_review": "verified"
                    if visual_evidence.get("visual_gate_status") == "pass"
                    else None,
                },
            )
            decision["acceptance_gates"][scenario["scenario_id"]] = scenario_gate
    decision["acceptance_gate_summary"] = summarize_acceptance_gates(decision["acceptance_gates"])
    if normalized["source_platform"] == "temu":
        decision.update(
            {
                "decision": "reference_only" if score["score"] >= 70 else "review",
                "collection_eligibility": "not_eligible",
                "listing_allowed": False,
                "reasons": score["reasons"],
                "next_action": "trend_report_only",
                "operational_judgment": "仅供参考",
            }
        )
    elif risk_scan["matched"]:
        decision.update(
            {
                "decision": "review",
                "collection_eligibility": "needs_review",
                "reasons": ["High-risk exclusion keyword matched; product cannot auto-pass.", *score["reasons"]],
                "next_action": "human_risk_review",
                "operational_judgment": "人工复核",
            }
        )
    elif "negative_potential_index" in score["risk_flags"] or score["score"] < 50:
        decision.update(
            {
                "decision": "reject",
                "collection_eligibility": "not_eligible",
                "reasons": score["reasons"] or ["Decision score is below the listing threshold."],
                "next_action": "do_not_collect",
                "operational_judgment": "放弃",
            }
        )
    elif (
        gate["status"] == "pass"
        and visual_evidence["visual_gate_status"] == "pass"
        and score["score"] >= 75
        and not pass_blocking_risk_flags(score["risk_flags"])
        and decision["acceptance_gate_summary"]["status"] == "pass"
    ):
        decision.update(
            {
                "decision": "pass",
                "reasons": [
                    "Amazon candidate, source metrics score, risk scan, pricing, and exact same-product gate passed.",
                    *score["reasons"],
                ],
                "next_action": "collect_to_dianxiaomi_dry_run",
                "queue_eligible": True,
                "operational_judgment": "推荐采集",
            }
        )
    elif gate["status"] == "pass" and visual_evidence["visual_gate_status"] == "pass" and decision["acceptance_gate_summary"]["status"] != "pass":
        status = decision["acceptance_gate_summary"]["status"]
        decision.update(
            {
                "decision": "blocked" if status == "blocked" else "reject" if status == "reject" else "review",
                "collection_eligibility": "blocked" if status == "blocked" else "not_eligible" if status == "reject" else "needs_review",
                "reasons": [
                    "Active acceptance scenario did not pass; Koko cannot promote this item into collection.",
                    *decision["acceptance_gate_summary"]["reasons"],
                    *score["reasons"],
                ],
                "next_action": "collect_more_evidence" if status == "blocked" else "do_not_collect" if status == "reject" else "human_review",
                "operational_judgment": "阻塞" if status == "blocked" else "放弃" if status == "reject" else "人工复核",
            }
        )
    elif gate["status"] == "review":
        decision.update(
            {
                "decision": "review",
                "collection_eligibility": "needs_review",
                "reasons": [*gate["reasons"], *score["reasons"]],
                "next_action": "human_review",
                "operational_judgment": "人工复核",
            }
        )
    elif gate["status"] == "reject":
        decision.update(
            {
                "decision": "reject",
                "collection_eligibility": "not_eligible",
                "reasons": [*gate["reasons"], *score["reasons"]],
                "next_action": "do_not_collect",
                "operational_judgment": "放弃",
            }
        )
    else:
        decision.update(
            {
                "decision": "review",
                "collection_eligibility": "needs_review",
                "reasons": [*gate["reasons"], *score["reasons"]],
                "next_action": "human_review",
                "operational_judgment": "人工复核",
            }
        )
    return decision


def queue_rejection_reason(decision: dict[str, Any]) -> str:
    if decision.get("source_platform") != "amazon":
        return "Only Amazon listing candidates can enter Dianxiaomi queue."
    if decision.get("decision") != "pass":
        return f"Decision is {decision.get('decision')}, not pass."
    if decision.get("listing_policy") != "listing_candidate":
        return f"listing_policy is {decision.get('listing_policy')}, not listing_candidate."
    if decision.get("collection_eligibility") != "eligible":
        return f"collection_eligibility is {decision.get('collection_eligibility')}, not eligible."
    if decision.get("listing_allowed") is not True:
        return "listing_allowed is not true."
    gate = decision.get("exact_same_product_gate") or {}
    if gate.get("status") != "pass":
        return f"exact_same_product_gate is {gate.get('status')}, not pass."
    visual = decision.get("visual_evidence") or {}
    if visual.get("visual_gate_status") != "pass":
        return f"visual_gate_status is {visual.get('visual_gate_status')}, not pass."
    if decision.get("risk_scan", {}).get("matched"):
        return "High-risk keyword matched; automatic pass is blocked."
    if not decision.get("pricing"):
        return "Pricing rule output is missing."
    return ""


def build_dianxiaomi_queue(decisions: list[dict[str, Any]], suppliers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    queue: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    queued_source_ids: set[str] = set()
    for decision in decisions:
        reason = queue_rejection_reason(decision)
        if reason:
            rejected.append(
                {
                    "decision_id": decision["decision_id"],
                    "source_product_id": decision["source_product_id"],
                    "reason": reason,
                }
            )
            continue
        if decision["source_product_id"] in queued_source_ids:
            rejected.append(
                {
                    "decision_id": decision["decision_id"],
                    "source_product_id": decision["source_product_id"],
                    "reason": "Duplicate source_product_id is already queued.",
                }
            )
            continue
        supplier = suppliers[decision["supplier_candidate_id"]]
        queued_source_ids.add(decision["source_product_id"])
        queue.append(
            {
                "queue_id": f"dxm-{decision['decision_id']}",
                "decision_id": decision["decision_id"],
                "source_product_id": decision["source_product_id"],
                "source_platform": decision["source_platform"],
                "supplier_candidate_id": decision["supplier_candidate_id"],
                "supplier_platform": "1688",
                "product_url": supplier["product_url"],
                "pricing": decision["pricing"],
                "score": decision["score"],
                "score_breakdown": decision["score_breakdown"],
                "status": "queued",
                "dry_run": True,
                "requires_user_confirmation": True,
            }
        )
    return {"queue": queue, "rejected": rejected}


def run_dry_run() -> dict[str, Any]:
    fixtures = fixture_data()
    samples = load_field_mapping_fixtures()
    normalized_records = normalized_field_mapping_records()
    amazon = apply_listing_policy(normalized_records["amazon_source"])
    temu = apply_listing_policy(normalized_records["temu_reference"])
    supplier = normalized_records["supplier_candidate"]
    supplier["offer_id"] = supplier["supplier_candidate_id"]
    amazon_exact_supplier = deepcopy(supplier)
    amazon_exact_supplier["title"] = "Reflective running belt phone holder"
    negative_suppliers = [
        normalized_supplier_fixture(samples, "exact_gate_negative_pack_count"),
        normalized_supplier_fixture(samples, "exact_gate_negative_structure_accessory"),
        normalized_supplier_fixture(samples, "exact_gate_negative_b0btj68lsc_same_use_case"),
    ]
    temu_filter = evaluate_temu_filter(temu)
    temu_amazon_lookup = normalized_records["aliprice_cross_validation"]
    decisions = [
        decide(amazon, amazon_exact_supplier),
        *(decide({**amazon, "source_product_id": f"{amazon['source_product_id']}-{item['offer_id']}"}, item) for item in negative_suppliers),
        decide(temu, supplier),
    ]
    suppliers = {item["offer_id"]: item for item in [supplier, *negative_suppliers]}
    queue = build_dianxiaomi_queue(decisions, suppliers)
    source_index = {amazon["source_product_id"]: amazon, temu["source_product_id"]: temu}
    write_contact_sheets(decisions, source_index, suppliers)
    return {
        "schema_version": "koko_running.v1_0_0.value_loop_result.p0",
        "product_layers": ["soul", "virtualized_skill", "mcp"],
        "dry_run": True,
        "live_network_called": False,
        "live_business_actions_executed": False,
        "field_mapping_validated": True,
        "active_acceptance_scenarios": acceptance_scenario_manifest(ACTIVE_ACCEPTANCE_SCENARIOS),
        "normalized_records": normalized_records,
        "sources": [amazon, temu],
        "temu_filter_result": temu_filter,
        "temu_to_amazon_cross_validation": temu_amazon_lookup,
        "mcp_recall": fixtures["mcp_recall"],
        "exact_same_product_gate_fixtures": {
            "positive_supplier_candidate_id": amazon_exact_supplier["offer_id"],
            "negative_supplier_candidate_ids": [item["offer_id"] for item in negative_suppliers],
            "user_reviewed_rejected_b0btj68lsc_offer_urls": samples[
                "exact_gate_negative_b0btj68lsc_same_use_case"
            ]["user_reviewed_rejected_offer_urls"],
            "calibration_note": "same product type != exact same product; B0BTJ68LSC-style waterproof phone pouches remain review/reject only.",
        },
        "contact_sheet_evidence": [
            {
                "source_product_id": decision["source_product_id"],
                "supplier_candidate_id": decision["supplier_candidate_id"],
                "contact_sheet_path": decision["visual_evidence"]["contact_sheet_path"],
                "visual_gate_status": decision["visual_evidence"]["visual_gate_status"],
                "visual_mismatch_reasons": decision["visual_evidence"]["visual_mismatch_reasons"],
            }
            for decision in decisions
        ],
        "decisions": decisions,
        "dianxiaomi_queue": queue,
        "business_conclusion": "P0 proves a decision-gated Koko value loop: source evidence is converted into pass/review/reject/blocked with user-scenario acceptance gates.",
    }


def render_report(result: dict[str, Any]) -> str:
    decisions_by_judgment: dict[str, list[dict[str, Any]]] = {
        "推荐采集": [],
        "仅供参考": [],
        "人工复核": [],
        "放弃": [],
    }
    for decision in result["decisions"]:
        decisions_by_judgment.setdefault(decision["operational_judgment"], []).append(decision)
    lines = [
        "# Koko Running v1.0.0 P0 Value Loop Dry Run",
        "",
        f"- Dry run: `{result['dry_run']}`",
        f"- Live network called: `{result['live_network_called']}`",
        f"- Live business actions executed: `{result['live_business_actions_executed']}`",
        f"- Product layers: `{', '.join(result['product_layers'])}`",
        f"- Active acceptance scenarios: `{', '.join(item['scenario_id'] for item in result['active_acceptance_scenarios'])}`",
        "",
        "## Active Acceptance Scenarios",
        "",
    ]
    for scenario in result["active_acceptance_scenarios"]:
        lines.append(
            "- `{}`: `{}` criteria `{}`".format(
                scenario["scenario_id"],
                scenario.get("scenario_name") or "",
                scenario["criterion_count"],
            )
        )
    lines.extend(
        [
            "",
        "## Operating Summary",
        "",
        "### 推荐采集",
        ]
    )
    if decisions_by_judgment["推荐采集"]:
        for decision in decisions_by_judgment["推荐采集"]:
            lines.append(f"- `{decision['source_product_id']}` score `{decision['score']}`: {'; '.join(decision['reasons'])}")
    else:
        lines.append("- None.")
    lines.extend(["", "### 仅供参考"])
    if decisions_by_judgment["仅供参考"]:
        for decision in decisions_by_judgment["仅供参考"]:
            lines.append(f"- `{decision['source_product_id']}` score `{decision['score']}`: {'; '.join(decision['reasons'])}")
    else:
        lines.append("- None.")
    lines.extend(["", "### 人工复核"])
    if decisions_by_judgment["人工复核"]:
        for decision in decisions_by_judgment["人工复核"]:
            lines.append(f"- `{decision['source_product_id']}` score `{decision['score']}`: {'; '.join(decision['reasons'])}")
    else:
        lines.append("- None.")
    lines.extend(["", "### 放弃原因"])
    if decisions_by_judgment["放弃"]:
        for decision in decisions_by_judgment["放弃"]:
            lines.append(f"- `{decision['source_product_id']}` score `{decision['score']}`: {'; '.join(decision['reasons'])}")
    else:
        lines.append("- None in this dry-run.")
    lines.extend(["", "## Exact Same-Product Gate", ""])
    lines.append(
        "- 运营口径：same product type 不是 exact same product；同用途、同类目、同关键词不能自动进入采集队列。"
    )
    lines.append("- 同款通过条件：包装数量、组合、颜色、轮廓结构、开口方式、配件、手机窗口布局、品牌/IP 风险字段全部一致。")
    lines.append("- Temu 仍仅供趋势参考，不因 exact gate 或高分进入店小秘队列。")
    rejected_b0_urls = result["exact_same_product_gate_fixtures"].get("user_reviewed_rejected_b0btj68lsc_offer_urls", [])
    if rejected_b0_urls:
        lines.append(
            "- 用户已判定 B0BTJ68LSC same-use-case 1688 候选不是同款，只能 review/reject："
            + ", ".join(f"`{url}`" for url in rejected_b0_urls)
        )
    for decision in result["decisions"]:
        gate = decision["exact_same_product_gate"]
        if gate["gate_status"] == "pass":
            gate_text = "同款通过：身份字段全部一致，可以进入后续 Amazon 采集候选判断。"
        elif gate["gate_status"] == "review":
            gate_text = "同类不同款待复核：身份字段不完整或存在非致命冲突，不能自动采集。"
        elif gate["gate_status"] == "reject":
            gate_text = "同类不同款拦截：关键身份字段冲突，不能采集。"
        else:
            gate_text = "不适用：该来源不是 Amazon 采集候选。"
        conflicts = gate.get("mismatch_reasons") or ["none"]
        lines.append(
            f"- `{decision['source_product_id']}` / supplier `{decision['supplier_candidate_id']}`: "
            f"`{gate['gate_status']}`, exact_match `{gate['exact_match']}`, confidence `{gate['confidence']}`. "
            f"{gate_text} 冲突字段：{'; '.join(conflicts)}"
        )
    lines.extend(["", "## Visual Evidence / Contact Sheet", ""])
    lines.append(
        "- Contact sheets are offline audit evidence generated from local fixture placeholders; they do not prove live image fetching is complete."
    )
    lines.append("- Queue binding: Amazon candidates require `visual_gate_status=pass`; reject/review/reference_only evidence cannot enter the dry-run queue.")
    for item in result.get("contact_sheet_evidence", []):
        mismatches = item.get("visual_mismatch_reasons") or ["none"]
        lines.append(
            f"- `{item['source_product_id']}` / supplier `{item['supplier_candidate_id']}`: "
            f"`{item['visual_gate_status']}`; contact sheet `{item['contact_sheet_path']}`; "
            f"visual conflicts: {'; '.join(mismatches)}"
        )
    lines.extend(
        [
            "",
        "## Decisions",
        ]
    )
    for decision in result["decisions"]:
        acceptance_gate_lines: list[str] = []
        for scenario_id, gate_result in (decision.get("acceptance_gates") or {}).items():
            summary = gate_result.get("summary") or {}
            acceptance_gate_lines.append(
                "- Acceptance gate `{}`: `{}` (pass `{}`, review `{}`, reject `{}`, blocked `{}`)".format(
                    scenario_id,
                    gate_result.get("status"),
                    summary.get("pass_count", 0),
                    summary.get("review_count", 0),
                    summary.get("reject_count", 0),
                    summary.get("blocked_count", 0),
                )
            )
            for criterion_id, criterion_result in (gate_result.get("criteria") or {}).items():
                if criterion_result.get("status") == "pass":
                    continue
                acceptance_gate_lines.append(
                    "- Acceptance criterion `{}`: `{}` - {}".format(
                        criterion_id,
                        criterion_result.get("status"),
                        criterion_result.get("reason", "no reason"),
                    )
                )
        lines.extend(
            [
                "",
                f"### {decision['source_product_id']}",
                "",
                f"- Source platform: `{decision['source_platform']}`",
                f"- Listing policy: `{decision['listing_policy']}`",
                f"- Collection eligibility: `{decision['collection_eligibility']}`",
                f"- Queue eligible: `{decision['queue_eligible']}`",
                f"- Score: `{decision['score']}`",
                f"- Exact gate: `{decision['exact_same_product_gate']['gate_status']}`",
                f"- Exact match: `{decision['exact_same_product_gate']['exact_match']}`",
                f"- Exact gate confidence: `{decision['exact_same_product_gate']['confidence']}`",
                f"- Exact gate decision effect: `{decision['exact_same_product_gate']['decision_effect']}`",
                f"- Exact gate mismatches: {'; '.join(decision['exact_same_product_gate'].get('mismatch_reasons') or ['none'])}",
                *acceptance_gate_lines,
                f"- Visual gate: `{decision['visual_evidence']['visual_gate_status']}`",
                f"- Contact sheet: `{decision['visual_evidence']['contact_sheet_path']}`",
                f"- Visual mismatches: {'; '.join(decision['visual_evidence'].get('visual_mismatch_reasons') or ['none'])}",
                f"- Decision: `{decision['decision']}`",
                f"- Operational judgment: **{decision['operational_judgment']}**",
                f"- Next action: `{decision['next_action']}`",
                f"- Risk flags: `{', '.join(decision['risk_flags']) or 'none'}`",
                f"- Score breakdown: `{json.dumps(decision['score_breakdown'], ensure_ascii=False)}`",
                f"- Reasons: {'; '.join(decision['reasons'])}",
            ]
        )
    lines.extend(["", "## Dianxiaomi Dry-Run Queue", ""])
    queue = result["dianxiaomi_queue"]["queue"]
    lines.append(f"- Queued count: `{len(queue)}`")
    for queued in queue:
        pricing = queued["pricing"]
        lines.append(
            "- Queued `{}`: 1688 price `{}`, multiplier `{}` to `{}`, suggested `{}` to `{}`".format(
                queued["source_product_id"],
                pricing["supplier_price"],
                pricing["price_multiplier_range"][0],
                pricing["price_multiplier_range"][1],
                pricing["suggested_price_min"],
                pricing["suggested_price_max"],
            )
        )
    for rejected in result["dianxiaomi_queue"]["rejected"]:
        lines.append(f"- Rejected `{rejected['source_product_id']}`: {rejected['reason']}")
    lines.extend(
        [
            "",
            "## Temu Cross Validation",
            "",
            f"- Temu filter matched rules: `{', '.join(result['temu_filter_result']['matched_rules'])}`",
            f"- Temu listing policy: `{result['temu_filter_result']['listing_policy']}`",
            f"- Temu collection eligibility: `{result['temu_filter_result']['collection_eligibility']}`",
            f"- Aliprice reverse lookup status: `{result['temu_to_amazon_cross_validation']['status']}`",
            f"- Collection target platform: `{result['temu_to_amazon_cross_validation']['collection_target_platform']}`",
        ]
    )
    lines.extend(["", "## Business Conclusion", "", result["business_conclusion"], ""])
    return "\n".join(lines)


def write_outputs(result: dict[str, Any]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")


def main() -> None:
    result = run_dry_run()
    write_outputs(result)
    print(json.dumps({"result": str(RESULT_PATH), "report": str(REPORT_PATH)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
