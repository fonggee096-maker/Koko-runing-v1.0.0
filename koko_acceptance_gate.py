from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Any


CURRENT_DATE = date(2026, 6, 14)
DEFAULT_USD_CNY = 7.2

BUILTIN_SCENARIOS: dict[str, dict[str, Any]] = {}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        for key in ("amount", "value", "price"):
            parsed = _number(value.get(key))
            if parsed is not None:
                return parsed
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(match.group(0)) if match else None


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _get_path(data: dict[str, Any], path: str) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def _first(data: dict[str, Any], paths: list[str]) -> Any:
    for path in paths:
        value = _get_path(data, path)
        if value not in (None, "", [], {}):
            return value
    return None


def _text(data: dict[str, Any], paths: list[str]) -> str:
    return " ".join(str(_get_path(data, path) or "") for path in paths).lower()


def _item(status: str, reason: str, **evidence: Any) -> dict[str, Any]:
    return {"status": status, "reason": reason, "evidence": evidence}


def _overall(results: dict[str, dict[str, Any]]) -> str:
    statuses = {item["status"] for item in results.values()}
    if "blocked" in statuses:
        return "blocked"
    if "reject" in statuses:
        return "reject"
    if "review" in statuses:
        return "review"
    return "pass"


def evaluate_acceptance_gate(
    *,
    source: dict[str, Any],
    supplier: dict[str, Any] | None = None,
    decision: dict[str, Any] | None = None,
    scenario: dict[str, Any],
    context: dict[str, Any] | None = None,
    today: date = CURRENT_DATE,
) -> dict[str, Any]:
    context = context or {}
    decision = decision or {}
    data = {
        "source": source,
        "supplier": supplier or {},
        "decision": decision,
        "context": context,
    }
    results: dict[str, dict[str, Any]] = {}

    for criterion in scenario.get("criteria") or []:
        cid = str(criterion["id"])
        kind = criterion.get("type")
        missing_status = criterion.get("missing_status", "review")

        if kind == "number_range":
            value = _number(_first(data, list(criterion.get("paths") or [])))
            if value is None:
                results[cid] = _item(missing_status, "required numeric evidence is missing")
                continue
            min_value = criterion.get("min")
            max_value = criterion.get("max")
            if min_value is not None and value < float(min_value):
                results[cid] = _item("reject", f"value is below minimum {min_value}", value=value)
            elif max_value is not None and value > float(max_value):
                results[cid] = _item("reject", f"value is above maximum {max_value}", value=value)
            else:
                quality = _first(data, list(criterion.get("evidence_quality_paths") or []))
                estimated_status = criterion.get("estimated_status")
                if quality == "estimated" and estimated_status:
                    results[cid] = _item(
                        estimated_status,
                        "estimated numeric evidence is inside required range; manual verification required",
                        value=value,
                        evidence_quality=quality,
                    )
                    continue
                results[cid] = _item("pass", "value is inside required range", value=value)
            continue

        if kind == "days_since_date_max":
            days = _number(_first(data, list(criterion.get("days_paths") or [])))
            listed_at = _parse_date(_first(data, list(criterion.get("date_paths") or [])))
            if days is None and listed_at:
                days = max(0, (today - listed_at).days)
            if days is None:
                results[cid] = _item(missing_status, "date or age evidence is missing")
            elif days <= float(criterion["max_days"]):
                results[cid] = _item("pass", "age is within limit", days_since_listing=days)
            else:
                results[cid] = _item("reject", "age exceeds limit", days_since_listing=days)
            continue

        if kind == "enum_any":
            value = str(_first(data, list(criterion.get("paths") or [])) or "")
            allowed = {str(item).upper() for item in criterion.get("allowed") or []}
            tokens = {token.strip().upper() for token in re.split(r"[,/+\s]+", value) if token.strip()}
            if not value:
                results[cid] = _item(missing_status, "enum evidence is missing")
            elif tokens & allowed:
                results[cid] = _item("pass", "allowed value found", value=value)
            else:
                results[cid] = _item("reject", "value is not allowed", value=value)
            continue

        if kind == "text_terms":
            text = _text(data, list(criterion.get("paths") or []))
            include = [str(term).lower() for term in criterion.get("include_any") or []]
            exclude = [str(term).lower() for term in criterion.get("exclude_any") or []]
            excluded = sorted(term for term in exclude if term in text)
            included = sorted(term for term in include if term in text)
            if excluded:
                results[cid] = _item("reject", "excluded terms found", hits=excluded)
            elif include and not included:
                results[cid] = _item(missing_status, "required text evidence not found", hits=[])
            else:
                results[cid] = _item("pass", "text evidence passed", hits=included)
            continue

        if kind == "exact_gate":
            status = _first(data, list(criterion.get("paths") or []))
            pass_values = set(criterion.get("pass_values") or ["pass"])
            if not supplier:
                results[cid] = _item("blocked", "supplier candidate is missing")
            elif status in pass_values:
                results[cid] = _item("pass", "exact gate passed", gate_status=status)
            else:
                results[cid] = _item(missing_status, "exact gate did not pass", gate_status=status)
            continue

        if kind == "supplier_present":
            results[cid] = _item("pass", "supplier candidate exists") if supplier else _item("blocked", "supplier candidate is missing")
            continue

        if kind == "profit_margin_min":
            margin_value = _number(_first(data, list(criterion.get("margin_paths") or [])))
            if margin_value is not None:
                if margin_value >= float(criterion["min_margin"]):
                    results[cid] = _item("pass", "net margin is above threshold", margin=round(margin_value, 4))
                else:
                    results[cid] = _item("reject", "net margin is below threshold", margin=round(margin_value, 4))
                continue
            source_price = _number(_first(data, list(criterion.get("source_price_paths") or [])))
            supplier_price_cny = _number(_first(data, list(criterion.get("supplier_price_paths") or [])))
            if not source_price or not supplier_price_cny:
                results[cid] = _item(missing_status, "profit evidence is incomplete")
                continue
            usd_cny = float(criterion.get("usd_cny", DEFAULT_USD_CNY))
            margin = round((source_price - supplier_price_cny / usd_cny) / source_price, 4)
            if margin >= float(criterion["min_margin"]):
                results[cid] = _item("pass", "estimated margin is above threshold", estimated_margin=margin)
            else:
                results[cid] = _item("reject", "estimated margin is below threshold", estimated_margin=margin)
            continue

        if kind == "manual_review":
            evidence = _first(data, list(criterion.get("evidence_paths") or []))
            if evidence in (True, "pass", "verified"):
                results[cid] = _item("pass", "manual/visual evidence verified")
            elif evidence in (False, "reject", "rejected", "fail", "failed"):
                results[cid] = _item("reject", "manual/visual evidence rejected")
            else:
                results[cid] = _item(criterion.get("default_status", "review"), criterion.get("reason", "manual review required"))
            continue

        results[cid] = _item("blocked", f"unknown criterion type: {kind}")

    status = _overall(results)
    return {
        "schema_version": "koko.acceptance_gate.v1",
        "scenario_id": scenario.get("scenario_id", "custom"),
        "scenario_name": scenario.get("scenario_name", "Custom acceptance scenario"),
        "status": status,
        "pass": status == "pass",
        "criteria": results,
        "summary": {
            "pass_count": sum(1 for item in results.values() if item["status"] == "pass"),
            "review_count": sum(1 for item in results.values() if item["status"] == "review"),
            "reject_count": sum(1 for item in results.values() if item["status"] == "reject"),
            "blocked_count": sum(1 for item in results.values() if item["status"] == "blocked"),
        },
    }


def load_acceptance_scenario(path: str | Path) -> dict[str, Any]:
    scenario_path = Path(path)
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    validate_acceptance_scenario(scenario)
    return scenario


def get_builtin_acceptance_scenario(scenario_id: str) -> dict[str, Any]:
    try:
        return BUILTIN_SCENARIOS[scenario_id]
    except KeyError as exc:
        raise ValueError(f"unknown built-in acceptance scenario: {scenario_id}") from exc


def validate_acceptance_scenario(scenario: dict[str, Any]) -> None:
    if not isinstance(scenario, dict):
        raise ValueError("acceptance scenario must be a JSON object")
    if not scenario.get("scenario_id"):
        raise ValueError("acceptance scenario requires scenario_id")
    criteria = scenario.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("acceptance scenario requires non-empty criteria")
    seen: set[str] = set()
    supported = {
        "number_range",
        "days_since_date_max",
        "enum_any",
        "text_terms",
        "exact_gate",
        "supplier_present",
        "profit_margin_min",
        "manual_review",
    }
    for criterion in criteria:
        if not isinstance(criterion, dict):
            raise ValueError("acceptance criterion must be an object")
        cid = criterion.get("id")
        if not cid:
            raise ValueError("acceptance criterion requires id")
        if cid in seen:
            raise ValueError(f"duplicate acceptance criterion id: {cid}")
        seen.add(str(cid))
        kind = criterion.get("type")
        if kind not in supported:
            raise ValueError(f"unsupported acceptance criterion type: {kind}")


def summarize_acceptance_gates(acceptance_gates: dict[str, dict[str, Any]]) -> dict[str, Any]:
    statuses = [gate.get("status", "blocked") for gate in acceptance_gates.values()]
    if not statuses:
        overall = "pass"
    elif "blocked" in statuses:
        overall = "blocked"
    elif "reject" in statuses:
        overall = "reject"
    elif "review" in statuses:
        overall = "review"
    else:
        overall = "pass"

    reasons: list[str] = []
    for scenario_id, gate in acceptance_gates.items():
        for criterion_id, criterion in (gate.get("criteria") or {}).items():
            status = criterion.get("status")
            if status == "pass":
                continue
            reasons.append(
                "Acceptance gate `{}` criterion `{}` is `{}`: {}".format(
                    scenario_id,
                    criterion_id,
                    status,
                    criterion.get("reason", "no reason"),
                )
            )
    return {
        "status": overall,
        "pass": overall == "pass",
        "reasons": reasons,
    }


def acceptance_scenario_manifest(scenarios: list[dict[str, Any]]) -> list[dict[str, Any]]:
    manifest: list[dict[str, Any]] = []
    for scenario in scenarios:
        manifest.append(
            {
                "scenario_id": scenario.get("scenario_id"),
                "scenario_name": scenario.get("scenario_name"),
                "criterion_count": len(scenario.get("criteria") or []),
                "criterion_ids": [item.get("id") for item in scenario.get("criteria") or []],
            }
        )
    return manifest


USER_TEST_20260613_SCENARIO: dict[str, Any] = {
    "scenario_id": "user_test_20260613_high_threshold_selection",
    "scenario_name": "2026-06-13 high-threshold functional product selection",
    "criteria": [
        {"id": "monthly_sales_600_3000", "type": "number_range", "paths": ["source.source_metrics.child_monthly_sales_midpoint"], "min": 600, "max": 3000},
        {"id": "listed_within_90_days", "type": "days_since_date_max", "days_paths": ["source.source_metrics.days_since_listing", "source.days_since_listing"], "date_paths": ["source.source_metrics.listed_at", "source.listed_at"], "max_days": 90},
        {"id": "functional_non_aesthetic_product", "type": "enum_any", "paths": ["source.source_metrics.functional_use_case_status"], "allowed": ["pass"], "missing_status": "review"},
        {"id": "qualification_risk_exclusion", "type": "text_terms", "paths": ["source.title", "source.category"], "exclude_any": ["toy", "baby", "kids", "children", "medical", "medicine", "supplement", "food", "cosmetic", "battery", "electric", "electrical", "usb", "led", "bluetooth", "wireless", "charger", "charge", "plug", "voltage", "lithium"]},
        {"id": "ip_logo_patent_visual_review", "type": "manual_review", "evidence_paths": ["context.visual_ip_logo_patent_review"], "default_status": "review", "reason": "logo / patent / product-body IP risk requires visual review"},
        {"id": "variant_count_le_3", "type": "number_range", "paths": ["source.source_metrics.variant_count", "source.variant_count"], "max": 3},
        {"id": "fulfillment_fba_fbm_only", "type": "enum_any", "paths": ["source.source_metrics.fulfillment_method_normalized", "source.source_metrics.fulfillment_method", "source.fulfillment_method"], "allowed": ["FBA", "FBM", "AMZFBA"]},
        {
            "id": "seller_count_ge_2",
            "type": "number_range",
            "paths": ["source.source_metrics.seller_count", "source.seller_count", "source.source_metrics.same_product_seller_count_estimated"],
            "evidence_quality_paths": ["source.source_metrics.same_product_seller_count_evidence_quality"],
            "estimated_status": "review",
            "min": 2,
        },
        {
            "id": "temu_competition_0_2",
            "type": "number_range",
            "paths": ["context.temu_competition_count", "source.source_metrics.temu_competition_count", "source.source_metrics.temu_competition_count_estimated"],
            "evidence_quality_paths": ["source.source_metrics.temu_competition_count_evidence_quality"],
            "estimated_status": "review",
            "max": 2,
        },
        {"id": "supplier_present", "type": "supplier_present"},
        {"id": "1688_exact_same_supplier", "type": "exact_gate", "paths": ["decision.exact_same_product_gate.gate_status", "decision.exact_same_product_gate.status"], "pass_values": ["pass"]},
        {
            "id": "profit_opportunity",
            "type": "profit_margin_min",
            "margin_paths": ["decision.pricing.net_margin", "decision.pricing.estimated_net_margin"],
            "source_price_paths": ["source.price"],
            "supplier_price_paths": ["supplier.price", "decision.pricing.supplier_price"],
            "min_margin": 0.35,
        },
    ],
}

BUILTIN_SCENARIOS[USER_TEST_20260613_SCENARIO["scenario_id"]] = USER_TEST_20260613_SCENARIO
