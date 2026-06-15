#!/usr/bin/env python3
"""Koko Running v1.0.0 live value-loop executor."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P0_DIR = HERE.parent / "p0-implementation"
OUT_DIR = HERE / "out"
RESULT_PATH = OUT_DIR / "koko_v100_live_value_loop_result.json"
REPORT_PATH = OUT_DIR / "koko_v100_live_value_loop_report.md"
OPERATIONAL_REPORT_PATH = OUT_DIR / "koko_v100_operational_decision_report.md"
TASK_INTENT_PATH = OUT_DIR / "task_intent.json"
SEARCH_STRATEGY_PATH = OUT_DIR / "search_strategy.json"
LIVE_IMAGE_DIR = OUT_DIR / "live_images"
LIVE_CONTACT_SHEET_DIR = OUT_DIR / "live_contact_sheets"
MANUAL_1688_IMAGE_REVIEW_PATH = OUT_DIR / "1688_manual_image_review_verdicts.json"
COMPLIANCE_MANUAL_REVIEW_PATH = OUT_DIR / "compliance_manual_review_verdicts.json"
MANUAL_REVIEW_WORKLIST_PATH = OUT_DIR / "manual_review_worklist.json"
DIANXIAOMI_HANDOFF_PAYLOAD_PATH = OUT_DIR / "dianxiaomi_handoff_payload.json"
KOKO_SCENE6_WRAPPER = HERE / "scripts" / "koko_scene6_dianxiaomi_live.py"
SCENE6_COLLECTION_QUEUE_PATH = OUT_DIR / "koko_scene6_collection_queue.json"
SCENE6_PRECONFIRM_RESULT_PATH = OUT_DIR / "koko_scene6_preconfirm_result.json"
SCENE6_PRECONFIRM_REPORT_PATH = OUT_DIR / "koko_scene6_preconfirm_report.md"
LIVE_PACKAGE_DIR = HERE / "user-live-delivery-package"
DISCOVERY_PATH = P0_DIR / "sorftime_mcp_discovery.json"
ALI1688_MODULE_PATH = P0_DIR / "ali1688_image_search_crawler_direct.py"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(P0_DIR) not in sys.path:
    sys.path.insert(0, str(P0_DIR))

from koko_field_mapping_adapter import normalize_1688_supplier_candidate, normalize_amazon_source, normalize_temu_reference  # noqa: E402
from koko_acceptance_gate import (  # noqa: E402
    acceptance_scenario_manifest,
    CURRENT_DATE as ACCEPTANCE_CURRENT_DATE,
    evaluate_acceptance_gate,
    load_acceptance_scenario,
    summarize_acceptance_gates,
)
from koko_parameter_models import parameter_model_contract  # noqa: E402
from koko_collection_service import (  # noqa: E402
    build_scene6_collection_queue as build_shared_scene6_collection_queue,
    collection_handoff_plan,
    pass_decisions_for_collection,
    review_decisions_for_collection,
)
import koko_report_service as report_service  # noqa: E402
import koko_v100_live_schema_probe as schema_probe  # noqa: E402
import koko_v100_value_loop_dry_run as dry_run  # noqa: E402
from ali1688_image_search_crawler_direct import search_1688_by_image_impl  # noqa: E402


ACCEPTANCE_SCENARIO_DIR = HERE / "acceptance_scenarios"
ACTIVE_ACCEPTANCE_SCENARIOS = [
    load_acceptance_scenario(ACCEPTANCE_SCENARIO_DIR / "user_test_20260613_high_threshold_selection.json")
]
DEFAULT_ACCEPTANCE_SCENARIO_PATHS = (
    ACCEPTANCE_SCENARIO_DIR / "user_test_20260613_high_threshold_selection.json",
)


SENSITIVE_PATTERN = re.compile(
    "|".join(
        [
            r"bear" + r"er\s+[^\s]+",
            r"author" + r"ization\s*[:=]\s*[^\s]+",
            r"api[_-]?" + r"key\s*[:=]\s*[^\s]+",
            r"tok" + r"en\s*[:=]\s*[^\s]+",
            r"coo" + r"kie\s*[:=]\s*[^\s]+",
            r"AKIA[0-9A-Z]{16}",
            r"key=[^&\s]+",
            r"password\s*[:=]\s*[^\s]+",
        ]
    ),
    re.IGNORECASE,
)

DEFAULT_SOURCE_TASK = {
    "model_id": "",
    "model": "custom",
    "category": "custom product selection task",
    "exclusions": [],
    "target_count": 0,
}
AMAZON_KEYWORD_FALLBACKS = (
    "garden hose connector",
    "kitchen cabinet organizer",
    "sink caddy organizer",
    "bike repair tool",
    "plant support clips",
    "cable organizer clips",
    "drawer divider organizer",
    "silicone drain protector",
    "car seat gap filler",
    "pet grooming glove",
    "fitness waist trimmer",
    "weighted vest",
    "running belt",
)
AMAZON_PAGE_RANGE = range(1, 4)
AMAZON_SAMPLE_LIMIT = 5
SUPPLIER_CANDIDATE_LIMIT = 3
PRODUCT_EXTRACT_LIMIT = 80

# Runtime controls (CLI / env configurable)
DEFAULT_AMAZON_TIMEOUT_SECONDS = 120
DEFAULT_SUPPLIER_TIMEOUT_SECONDS = 45
DEFAULT_SUPPLIER_WORKERS = 3
MAX_SUPPLIER_WORKERS = 6

_RUNTIME_CONFIG: dict[str, Any] = {}
_IMAGE_DOWNLOAD_CACHE: dict[str, dict[str, Any]] = {}
_IMAGE_DOWNLOAD_LOCKS: dict[str, threading.Lock] = {}
_IMAGE_DOWNLOAD_CACHE_LOCK = threading.Lock()


class RuntimeBudgetExceeded(Exception):
    """Raised to stop live work cleanly when the run budget is exhausted."""


def _now() -> float:
    return time.time()


def _runtime_profile(max_runtime_seconds: int | float) -> dict[str, Any]:
    return {
        "started_at": _now(),
        "max_runtime_seconds": max_runtime_seconds,
        "elapsed_seconds": 0.0,
        "phases": {
            "sorftime_search": {"count": 0, "elapsed_seconds": 0.0, "status": "pending"},
            "supplier_recall": {"count": 0, "elapsed_seconds": 0.0, "status": "pending"},
            "visual_evidence": {"count": 0, "elapsed_seconds": 0.0, "status": "pending"},
            "decision_build": {"count": 0, "elapsed_seconds": 0.0, "status": "pending"},
        },
    }


def _refresh_runtime_profile(result: dict[str, Any]) -> dict[str, Any]:
    profile = result["runtime_profile"]
    profile["elapsed_seconds"] = round(_now() - float(profile["started_at"]), 3)
    return profile


@contextmanager
def _stage_timer(result: dict[str, Any], stage: str):
    profile = result["runtime_profile"]
    phase = profile["phases"].setdefault(stage, {"count": 0, "elapsed_seconds": 0.0, "status": "pending"})
    phase["count"] += 1
    phase["status"] = "running"
    started = _now()
    try:
        yield phase
    except Exception:
        phase["status"] = "blocked"
        raise
    else:
        if phase.get("status") == "running":
            phase["status"] = "completed"
    finally:
        phase["elapsed_seconds"] = round(float(phase.get("elapsed_seconds") or 0.0) + (_now() - started), 3)
        _refresh_runtime_profile(result)


def _runtime_budget_exceeded(result: dict[str, Any]) -> bool:
    profile = _refresh_runtime_profile(result)
    return float(profile["elapsed_seconds"]) >= float(profile["max_runtime_seconds"])


def _block_for_runtime_budget(result: dict[str, Any]) -> None:
    result["status"] = "blocked"
    result["live_collection_result"] = "blocked"
    if "max_runtime_seconds_exceeded" not in result["blockers"]:
        result["blockers"].append("max_runtime_seconds_exceeded")
    _refresh_runtime_profile(result)


def _runtime_budget_exceeded_at_phase_start(result: dict[str, Any]) -> bool:
    if not _runtime_budget_exceeded(result):
        return False
    _block_for_runtime_budget(result)
    return True


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _coerce_config_int(raw: Any, default: int, min_value: int = 1) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    if value < min_value:
        return default
    return value


def _coerce_config_float(raw: Any, default: float, min_value: float = 0.1) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    if value < min_value:
        return default
    return value


def _coerce_config_bool(raw: Any, default: bool = False) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        value = raw.strip().lower()
        if value in {"1", "true", "yes", "on", "y"}:
            return True
        if value in {"0", "false", "no", "off", "n"}:
            return False
    return default


def _runtime_config() -> dict[str, Any]:
    return _RUNTIME_CONFIG


def _runtime_value(key: str, default: Any) -> Any:
    cfg = _runtime_config()
    return cfg[key] if key in cfg else default


def _runtime_value_or_default(key: str, default: Any) -> Any:
    value = _runtime_value(key, default)
    return default if value is None else value


def resolve_acceptance_scenario_path(raw_path: str | Path) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    candidate = ACCEPTANCE_SCENARIO_DIR / path
    if candidate.exists():
        return candidate
    return HERE / path


def active_acceptance_scenarios() -> list[dict[str, Any]]:
    raw_paths = _runtime_value("acceptance_scenario_paths", None)
    if raw_paths:
        paths = [resolve_acceptance_scenario_path(path) for path in raw_paths]
        return [load_acceptance_scenario(path) for path in paths]
    return list(ACTIVE_ACCEPTANCE_SCENARIOS)


def source_task_from_runtime() -> dict[str, Any]:
    scenarios = active_acceptance_scenarios()
    scenario_profile = dict((scenarios[0] if scenarios else {}).get("task_profile") or {})
    task = {**DEFAULT_SOURCE_TASK, **scenario_profile}
    runtime_model_id = _runtime_value("task_model_id", None)
    runtime_model = _runtime_value("task_model", None)
    task["model_id"] = _runtime_value_or_default("task_model_id", task.get("model_id"))
    task["model"] = _runtime_value_or_default("task_model", task.get("model"))
    task["category"] = _runtime_value_or_default("task_category", task.get("category"))
    task["target_count"] = _coerce_config_int(
        _runtime_value_or_default("task_target_count", task.get("target_count", 0)),
        _coerce_config_int(task.get("target_count", 0), 0, min_value=0),
        min_value=0,
    )
    runtime_exclusions = _runtime_value("task_exclusions", None)
    if runtime_exclusions:
        if isinstance(runtime_exclusions, str):
            task["exclusions"] = [item.strip() for item in runtime_exclusions.split(",") if item.strip()]
        else:
            task["exclusions"] = [str(item).strip() for item in runtime_exclusions if str(item).strip()]
    else:
        task["exclusions"] = list(task.get("exclusions") or [])
    task["scenario_id"] = (scenarios[0] if scenarios else {}).get("scenario_id")
    model_ref = runtime_model_id or runtime_model or task.get("model_id") or task.get("model")
    task["selected_parameter_model"] = parameter_model_contract(str(model_ref or ""))
    return task


def ensure_source_task_parameter_model(task: dict[str, Any] | None) -> dict[str, Any]:
    current = dict(task or {})
    if not current:
        return source_task_from_runtime()
    if not current.get("model_id"):
        current["model_id"] = source_task_from_runtime().get("model_id", "")
    model_ref = current.get("model_id") or current.get("model")
    current["selected_parameter_model"] = parameter_model_contract(str(model_ref or ""))
    return current


def _clean_mapping(data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value not in (None, "", [], {})}


def normalize_custom_params(raw: dict[str, Any] | None) -> dict[str, Any]:
    raw = dict(raw or {})
    keywords = raw.get("keywords") or raw.get("include_keywords") or []
    if isinstance(keywords, str):
        keywords = [item.strip() for item in keywords.split(",") if item.strip()]
    exclude_keywords = raw.get("exclude_keywords") or []
    if isinstance(exclude_keywords, str):
        exclude_keywords = [item.strip() for item in exclude_keywords.split(",") if item.strip()]
    risk_exclusions = raw.get("risk_exclusions") or []
    if isinstance(risk_exclusions, str):
        risk_exclusions = [item.strip() for item in risk_exclusions.split(",") if item.strip()]
    filters = dict(raw.get("filters") or {})
    for source_key, filter_key in (
        ("price_min", "price_min"),
        ("price_max", "price_max"),
        ("min_margin", "margin_min"),
        ("weight_min", "weight_min"),
        ("weight_max", "weight_max"),
        ("seller_count_min", "seller_count_min"),
        ("seller_count_max", "seller_count_max"),
        ("variant_count_max", "variation_max"),
    ):
        if raw.get(source_key) not in (None, ""):
            filters[filter_key] = raw.get(source_key)
    source_strategy = str(raw.get("source_strategy") or "amazon_and_temu").strip()
    if source_strategy not in {"amazon_listing_candidate", "temu_reference", "amazon_and_temu"}:
        source_strategy = "amazon_and_temu"
    allow_temu_reference = _coerce_config_bool(raw.get("allow_temu_reference", source_strategy in {"temu_reference", "amazon_and_temu"}), True)
    return _clean_mapping(
        {
            "schema_version": "koko_running.task_intent.v1",
            "user_goal": raw.get("user_goal") or raw.get("goal"),
            "target_platform": raw.get("target_platform") or "amazon",
            "category": raw.get("category"),
            "keywords": keywords,
            "price_range": _clean_mapping({"min": raw.get("price_min"), "max": raw.get("price_max"), "currency": raw.get("currency") or "USD"}),
            "exclude_keywords": exclude_keywords,
            "risk_exclusions": risk_exclusions,
            "min_margin": raw.get("min_margin"),
            "target_count": raw.get("target_count") or raw.get("collection_limit"),
            "source_strategy": source_strategy,
            "allow_temu_reference": allow_temu_reference,
            "collection_enabled": _coerce_config_bool(raw.get("collection_enabled", True), True),
            "custom_filters": _clean_mapping(filters),
        }
    )


def task_intent_from_runtime(source_task: dict[str, Any] | None = None) -> dict[str, Any]:
    source_task = source_task or source_task_from_runtime()
    custom = normalize_custom_params(_runtime_value("custom_params", {}))
    merged = {
        **custom,
        "selected_parameter_model": source_task.get("selected_parameter_model"),
    }
    if not merged.get("category"):
        merged["category"] = source_task.get("category")
    if not merged.get("target_count"):
        merged["target_count"] = source_task.get("target_count")
    if not merged.get("exclude_keywords"):
        merged["exclude_keywords"] = list(source_task.get("exclusions") or [])
    return merged


def search_strategy_from_intent(intent: dict[str, Any]) -> dict[str, Any]:
    selected = intent.get("selected_parameter_model") or {}
    model_filters = dict(selected.get("filters") or {})
    custom_filters = dict(intent.get("custom_filters") or {})
    merged_filters = {**model_filters, **custom_filters}
    unsupported = sorted(set(selected.get("unsupported_filters") or []) | set(custom_filters))
    return {
        "schema_version": "koko_running.search_strategy.v1",
        "source_strategy": intent.get("source_strategy"),
        "target_platform": intent.get("target_platform"),
        "category": intent.get("category"),
        "keywords": intent.get("keywords") or amazon_search_plan_keywords(),
        "target_count": intent.get("target_count"),
        "allow_temu_reference": bool(intent.get("allow_temu_reference")),
        "collection_enabled": bool(intent.get("collection_enabled", True)),
        "parameter_model_id": selected.get("model_id"),
        "model_filters": model_filters,
        "custom_filter_overrides": custom_filters,
        "merged_filters": merged_filters,
        "unsupported_filters": unsupported,
        "unsupported_filters_policy": selected.get("unsupported_filters_policy") or "Unconfirmed filters remain audit-only and must not be silently dropped.",
    }


def set_runtime_config(config: dict[str, Any]) -> None:
    global _RUNTIME_CONFIG
    _RUNTIME_CONFIG = dict(config)


def _set_runtime_config(config: dict[str, Any]) -> None:
    set_runtime_config(config)


def sanitize_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    if text.startswith(("http://", "https://")):
        parts = urlsplit(text)
        text = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    text = SENSITIVE_PATTERN.sub("[REDACTED]", text)
    return text[:220]


def safe_preview(value: Any, depth: int = 0) -> Any:
    if depth >= 2:
        if isinstance(value, dict):
            return "object"
        if isinstance(value, list):
            return "array"
        return type(value).__name__
    if isinstance(value, dict):
        return {str(key): safe_preview(child, depth + 1) for key, child in list(value.items())[:12]}
    if isinstance(value, list):
        return [safe_preview(value[0], depth + 1)] if value else []
    return sanitize_scalar(value)


def summarize_shape(value: Any, sample_count: int = 1) -> dict[str, Any]:
    return schema_probe.summarize_shape(value, sample_count)


def dotenv_related_key_names(path: Path) -> list[str]:
    if not path.exists():
        return []
    keys: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        if any(part in key.lower() for part in ("sorftime", "adspower", "dianxiaomi", "1688", "temu")):
            keys.append(key)
    return sorted(set(keys))


def preflight_summary() -> dict[str, Any]:
    env_names = sorted(
        name
        for name in os.environ
        if any(part in name.lower() for part in ("sorftime", "adspower", "dianxiaomi", "1688", "temu"))
    )
    config_files = [
        Path.home() / ".hermes" / ".env",
        HERE / ".env.local",
        Path.home() / ".hermes" / "config.yaml",
    ]
    return {
        "operator_authorization": True,
        "env_names_present": env_names,
        "dotenv_related_key_names": {path.name: dotenv_related_key_names(path) for path in config_files},
        "config_files": [{"basename": path.name, "exists": path.exists()} for path in config_files],
        "env_values_printed": False,
        "config_values_printed": False,
    }


def default_result(sample_limit: int = AMAZON_SAMPLE_LIMIT, supplier_limit: int = SUPPLIER_CANDIDATE_LIMIT, runtime_config: dict[str, Any] | None = None) -> dict[str, Any]:
    run_id = f"koko-live-value-loop-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
    runtime_config = runtime_config or {}
    max_runtime_seconds = _coerce_config_int(runtime_config.get("max_runtime_seconds", 120), 120, min_value=1)
    source_task = source_task_from_runtime()
    task_intent = task_intent_from_runtime(source_task)
    search_strategy = search_strategy_from_intent(task_intent)
    return {
        "schema_version": "koko_running.v1_0_0.live_value_loop_result.v1",
        "run_id": run_id,
        "generated_at": now_iso(),
        "mode": "live",
        "dry_run": False,
        "live_network_called": False,
        "live_business_actions_executed": False,
        "live_collection_attempted": False,
        "runtime_config": runtime_config,
        "runtime_profile": _runtime_profile(max_runtime_seconds),
        "active_acceptance_scenarios": acceptance_scenario_manifest(active_acceptance_scenarios()),
        "live_collection_result": "not_attempted",
        "status": "blocked",
        "source_task": source_task,
        "task_intent": task_intent,
        "search_strategy_contract": search_strategy,
        "preflight": preflight_summary(),
        "sorftime_amazon_call": call_record("mcp://sorftime/product_search"),
        "temu_call": {
            **call_record("mcp://sorftime/temu_product_search_from_name"),
            "listing_policy": "reference_only",
            "gate_evidence": {
                "reference_only": True,
                "collection_eligible": False,
                "direct_listing_allowed": False,
                "collection_queue_allowed": False,
            },
        },
        "supplier_recall_call": call_record("local://ali1688_image_search_crawler_direct.search_1688_by_image_impl"),
        "amazon_sample_count": 0,
        "amazon_attempts": [],
        "variant_count_enrichment_call": call_record("mcp://sorftime/product_variations"),
        "variant_count_enrichment": [],
        "seller_count_enrichment_call": call_record("mcp://sorftime/product_search"),
        "seller_count_enrichment": [],
        "temu_competition_enrichment_call": call_record("mcp://sorftime/temu_product_search_from_name"),
        "temu_competition_enrichment": [],
        "task_level_acceptance": {},
        "sample_limit": sample_limit,
        "supplier_candidate_limit": supplier_limit,
        "per_sample_evidence": [],
        "sources": [],
        "supplier_candidates": [],
        "decisions": [],
        "exact_same_product_gate_evidence": [],
        "pricing_evidence": [],
        "risk_gate_evidence": [],
        "dianxiaomi_handoff": {
            "attempted": False,
            "status": "blocked",
            "result_id_or_blocker": "blocked_dianxiaomi_entrypoint_missing",
            "handoff_payload_created": False,
            "handoff_payload_path": "",
            "collection_queue_path": "",
            "preconfirm_result_path": "",
            "preconfirm_report_path": "",
            "live_collection_attempted": False,
            "publish_attempted": False,
            "redacted_evidence": {
                "safe_live_entry_found": False,
                "entrypoint_found": False,
                "entrypoint_path": "",
                "allowed_actions": ["draft", "collection_queue", "import_queue", "user_confirm_handoff"],
                "publish_attempted": False,
            },
        },
        "user_action_required": [],
        "blockers": [],
        "secret_values_printed": False,
        "artifacts_written": [],
    }


def call_record(tool: str) -> dict[str, Any]:
    return {
        "attempted": False,
        "status": "blocked",
        "tool": tool,
        "call_count": 0,
        "sample_count": 0,
        "candidate_count": 0,
        "redacted_shape": {},
        "blocker": "",
        "warnings": [],
    }


def pick(raw: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    lowered = {str(key).lower(): key for key in raw}
    for alias in aliases:
        if alias in raw:
            return raw[alias]
        match = lowered.get(alias.lower())
        if match is not None:
            return raw[match]
    return None


def normalize_amazon_live(raw: dict[str, Any]) -> dict[str, Any]:
    asin = sanitize_scalar(pick(raw, ("产品ASIN码", "asin", "source_product_id", "product_id", "ProductId"))) or "amazon-live-unknown"
    product_url = sanitize_scalar(normalize_live_url(pick(raw, ("product_url", "url", "link", "产品链接"))))
    if (not product_url or "example.invalid" in str(product_url)) and asin != "amazon-live-unknown":
        product_url = f"https://www.amazon.com/dp/{asin}"
    source = {
        **raw,
        "source_product_id": asin,
        "source_platform": "amazon",
        "title": sanitize_scalar(pick(raw, ("标题", "title", "name", "ProductName", "productName"))),
        "image_url": sanitize_scalar(normalize_live_url(pick(raw, ("主图", "Photo", "image_url", "mainImage", "main_image", "image", "thumbnail")))) or "",
        "product_url": product_url,
        "price": pick(raw, ("价格", "Price", "price", "salePrice")),
        "category": sanitize_scalar(pick(raw, ("所属细分类目", "所属大类", "category", "categoryName"))),
        "evidence": {"source": "sorftime_mcp", "mode": "live"},
    }
    normalized = normalize_amazon_source(source)
    apply_listing_age_profile(normalized)
    apply_fulfillment_profile(normalized)
    apply_functional_product_profile(normalized)
    normalized["identity_fingerprint"] = infer_identity_fingerprint(normalized)
    return normalized


def normalize_temu_live(raw: dict[str, Any]) -> dict[str, Any]:
    source = {
        **raw,
        "source_product_id": sanitize_scalar(pick(raw, ("ProductId", "product_id", "source_product_id", "商品ID"))) or "temu-live-unknown",
        "source_platform": "temu",
        "title": sanitize_scalar(pick(raw, ("ProductName", "title", "name", "商品标题", "标题"))),
        "image_url": sanitize_scalar(normalize_live_url(pick(raw, ("Photo", "image_url", "mainImage", "main_image", "image", "主图", "thumbnail")))) or "",
        "product_url": sanitize_scalar(normalize_live_url(pick(raw, ("product_url", "url", "link", "商品链接")), "https://www.temu.com")) or "https://example.invalid/redacted-temu-product",
        "price": pick(raw, ("Price", "price", "价格")),
        "category": sanitize_scalar(pick(raw, ("category", "类目", "分类"))),
        "evidence": {"source": "sorftime_mcp", "mode": "live"},
    }
    normalized = normalize_temu_reference(source)
    normalized["listing_policy"] = "reference_only"
    normalized["collection_eligibility"] = "not_eligible"
    normalized["listing_allowed"] = False
    return normalized


def parse_listing_date(value: Any) -> date | None:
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


def apply_listing_age_profile(source: dict[str, Any], today: date = ACCEPTANCE_CURRENT_DATE) -> None:
    metrics = source.setdefault("source_metrics", {})
    listed_at = metrics.get("listed_at") or source.get("listed_at")
    parsed = parse_listing_date(listed_at)
    if parsed is None:
        metrics["days_since_listing"] = None
        metrics["listing_age_evidence_quality"] = "missing"
        metrics["listing_age_method"] = "listed_at_missing_or_unparseable"
        return
    metrics["listed_at"] = parsed.isoformat()
    metrics["days_since_listing"] = max(0, (today - parsed).days)
    metrics["listing_age_evidence_quality"] = "verified"
    metrics["listing_age_method"] = "listed_at_date_difference"
    metrics["listing_age_reference_date"] = today.isoformat()


def normalize_fulfillment_method(value: Any) -> dict[str, Any]:
    raw = "" if value is None else str(value).strip()
    text = raw.upper()
    methods: list[str] = []
    if any(term in text for term in ("AMZFBA", "AMAZON FBA", "FBA", "亚马逊配送")):
        methods.append("FBA")
    if any(term in text for term in ("FBM", "MFN", "MERCHANT", "卖家自发货", "自发货")):
        methods.append("FBM")
    methods = sorted(set(methods), key=("FBA", "FBM").index)
    if not raw:
        status = "missing"
        allowed = False
    elif methods and set(methods) <= {"FBA", "FBM"}:
        status = "pass"
        allowed = True
    else:
        status = "reject"
        allowed = False
    return {
        "raw": raw,
        "normalized": "+".join(methods) if methods else raw,
        "allowed_methods": methods,
        "status": status,
        "allowed": allowed,
    }


def apply_fulfillment_profile(source: dict[str, Any]) -> None:
    metrics = source.setdefault("source_metrics", {})
    raw = metrics.get("fulfillment_method") or source.get("fulfillment_method")
    profile = normalize_fulfillment_method(raw)
    metrics["fulfillment_method_raw"] = profile["raw"]
    metrics["fulfillment_method_normalized"] = profile["normalized"]
    metrics["fulfillment_allowed_methods"] = profile["allowed_methods"]
    metrics["fulfillment_gate_status"] = profile["status"]
    metrics["fulfillment_evidence_quality"] = "verified" if profile["raw"] else "missing"
    metrics["fulfillment_method"] = profile["normalized"] or profile["raw"]


def apply_functional_product_profile(source: dict[str, Any]) -> None:
    text = " ".join(
        str(item or "")
        for item in (
            source.get("title"),
            source.get("category"),
            (source.get("source_metrics") or {}).get("category_major"),
            (source.get("source_metrics") or {}).get("category_leaf"),
        )
    ).lower()
    functional_terms = {
        "weighted vest": "training load equipment",
        "weight vest": "training load equipment",
        "waist trimmer": "fitness sweat/waist support equipment",
        "sweat band": "fitness sweat/waist support equipment",
        "organizer": "storage/organization utility",
        "holder": "holding/mounting utility",
        "connector": "connection/repair utility",
        "garden hose": "garden watering utility",
        "water hose": "garden watering utility",
        "expandable hose": "garden watering utility",
        "hose nozzle": "garden watering spray utility",
        "water spray nozzle": "garden watering spray utility",
        "spray nozzle": "spray/watering utility",
        "sprayer": "spray/watering utility",
        "hose holder": "garden hose storage/support utility",
        "hose guide": "garden hose guide/support utility",
        "hose hanger": "garden hose storage/support utility",
        "bracket": "support/mounting utility",
        "rack": "storage/support utility",
        "hook": "hanging/support utility",
        "mount": "mounting utility",
        "adapter": "adapter utility",
        "valve": "flow-control utility",
        "tray": "storage/containment utility",
        "caddy": "storage/organization utility",
        "tensioner": "tensioning utility",
        "tool": "task-specific tool",
    }
    excluded_terms = {
        "acrylic": "aesthetic acrylic product",
        "decorative": "decorative/aesthetic product",
        "jewelry": "aesthetic/fashion product",
        "shirt": "apparel product",
        "dress": "apparel product",
        "pants": "apparel product",
        "shoes": "apparel product",
    }
    generic_bag_terms = ("fanny pack", "waist pack", "crossbody bag", "belt bag", "handbag", "purse")
    metrics = source.setdefault("source_metrics", {})
    if any(term in text for term in generic_bag_terms):
        functional_bag_signals = ("waterproof", "hydration", "running belt", "phone holder", "tool pouch", "insulated", "medical")
        if not any(signal in text for signal in functional_bag_signals):
            metrics["functional_use_case_status"] = "reject"
            metrics["functional_use_case_reason"] = "ordinary bag / waist-pack style product is excluded in this scenario"
            metrics["common_generic_risk"] = "high"
            return
    matched_exclusions = [reason for term, reason in excluded_terms.items() if term in text]
    if matched_exclusions:
        metrics["functional_use_case_status"] = "reject"
        metrics["functional_use_case_reason"] = "; ".join(sorted(set(matched_exclusions)))
        metrics["common_generic_risk"] = "high"
        return
    matched_functional = [reason for term, reason in functional_terms.items() if term in text]
    if matched_functional:
        metrics["functional_use_case_status"] = "pass"
        metrics["functional_use_case_reason"] = "; ".join(sorted(set(matched_functional)))
        metrics["common_generic_risk"] = "low"
        return
    metrics["functional_use_case_status"] = "review"
    metrics["functional_use_case_reason"] = "specific use-case/functionality is not clear from title/category"
    metrics["common_generic_risk"] = "unknown"


def infer_product_type_from_text(text: str, *, supplier: bool = False) -> str:
    normalized = text.lower()
    if any(term in normalized for term in ("garden hose nozzle", "hose nozzle", "water spray nozzle", "spray nozzle")):
        return "garden hose nozzle"
    if any(term in normalized for term in ("garden hose holder", "hose holder", "hose guide", "hose hanger")):
        return "garden hose storage/support accessory"
    if any(term in normalized for term in ("garden hose", "water hose", "expandable hose")):
        return "garden hose"
    if "weighted vest" in normalized or "weight vest" in normalized:
        return "weighted training vest"
    if any(term in normalized for term in ("waist trimmer", "waist trainer", "cincher")):
        return "fitness waist support/trimmer"
    if any(term in normalized for term in ("running belt", "phone holder belt")):
        return "running waist belt"
    if any(term in normalized for term in ("fanny pack", "waist pack", "belt bag")):
        return "waist pack/belt bag"
    if any(term in normalized for term in ("腰包", "跑步腰带")):
        return "running waist belt"
    return "1688 recalled product pending category confirmation" if supplier else "functional product pending category confirmation"


def infer_identity_fingerprint(product: dict[str, Any]) -> dict[str, Any]:
    text = " ".join(
        str(item or "")
        for item in (
            product.get("title"),
            product.get("category"),
            (product.get("source_metrics") or {}).get("category_major"),
            (product.get("source_metrics") or {}).get("category_leaf"),
        )
    )
    product_type = infer_product_type_from_text(text)
    return {
        "product_type": product_type,
        "pack_count": None,
        "bundle_composition": None,
        "color_combination": None,
        "shape_silhouette_structure": "inferred from live title only; visual structure not verified",
        "closure_opening_mechanism": None,
        "accessories_straps_components": None,
        "phone_window_layout_geometry": None,
        "brand_logo_ip_risk": "not verified from live evidence",
    }


def infer_supplier_identity(supplier: dict[str, Any]) -> dict[str, Any]:
    text = " ".join(str(item or "") for item in (supplier.get("title"), supplier.get("category")))
    product_type = infer_product_type_from_text(text, supplier=True)
    return {
        "product_type": product_type,
        "pack_count": None,
        "bundle_composition": None,
        "color_combination": None,
        "shape_silhouette_structure": "inferred from 1688 recall title only; visual structure not verified",
        "closure_opening_mechanism": None,
        "accessories_straps_components": None,
        "phone_window_layout_geometry": None,
        "brand_logo_ip_risk": "not verified from live evidence",
    }


def discover_sorftime_tools() -> set[str]:
    if not DISCOVERY_PATH.exists():
        return set()
    try:
        data = json.loads(DISCOVERY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    if data.get("status") != "connected":
        return set()
    return {tool["name"] for tool in data.get("tools", [])}


def connect_sorftime() -> tuple[str, Any, dict[str, Any]]:
    return schema_probe._connect_sorftime()


def call_sorftime(server: Any, tool_name: str, payload: dict[str, Any], timeout: float) -> Any:
    raw = schema_probe._mcp_call(server, tool_name, payload, timeout)
    return schema_probe._parse_tool_payload(raw)


def first_product_payload(parsed: Any) -> dict[str, Any] | None:
    return schema_probe._best_product_dict(parsed)


def product_object_score(value: dict[str, Any]) -> int:
    keys = {str(key).lower() for key in value}
    score = 0
    for aliases in (
        ("asin", "产品asin码", "productid", "product_id", "source_product_id"),
        ("title", "标题", "name", "productname", "product_name"),
        ("image_url", "mainimage", "main_image", "photo", "image", "主图"),
        ("product_url", "url", "link", "产品链接"),
        ("price", "价格", "saleprice"),
    ):
        if any(alias in keys for alias in aliases):
            score += 1
    return score


def extract_product_dicts(value: Any, *, max_depth: int = 8, max_items: int = PRODUCT_EXTRACT_LIMIT) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    seen: set[int] = set()

    def walk(node: Any, depth: int) -> None:
        if depth > max_depth or len(found) >= max_items:
            return
        if isinstance(node, dict):
            node_id = id(node)
            if node_id in seen:
                return
            seen.add(node_id)
            if product_object_score(node) >= 2:
                found.append(node)
            for child in node.values():
                walk(child, depth + 1)
        elif isinstance(node, list):
            for child in node[:max_items]:
                walk(child, depth + 1)
                if len(found) >= max_items:
                    break

    walk(value, 0)
    deduped: list[dict[str, Any]] = []
    keys_seen: set[str] = set()
    for item in sorted(found, key=product_object_score, reverse=True):
        identity = str(
            pick(item, ("产品ASIN码", "asin", "source_product_id", "product_id", "ProductId", "url", "product_url", "link"))
            or pick(item, ("标题", "title", "name", "ProductName", "productName"))
            or id(item)
        )
        if identity in keys_seen:
            continue
        keys_seen.add(identity)
        deduped.append(item)
    return deduped


def normalize_live_url(value: Any, base: str = "https://www.amazon.com") -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("//"):
        return f"https:{text}"
    if text.startswith("/"):
        return urljoin(base, text)
    return text


def run_sorftime_product_call(
    result: dict[str, Any],
    record_key: str,
    server: Any,
    server_cfg: dict[str, Any],
    tool_name: str,
    payload: dict[str, Any],
    normalizer: Callable[[dict[str, Any]], dict[str, Any]],
) -> dict[str, Any] | None:
    record = result[record_key]
    record.update({"attempted": True, "status": "blocked", "tool": f"mcp://sorftime/{tool_name}"})
    record["call_count"] += 1
    result["live_network_called"] = True
    try:
        parsed = call_sorftime(server, tool_name, payload, float(server_cfg.get("timeout") or 120))
        sample = first_product_payload(parsed)
        if not sample:
            record.update(
                {
                    "status": "blocked",
                    "redacted_shape": summarize_shape(parsed, 1),
                    "blocker": "no_recognizable_product_object",
                }
            )
            return None
        normalized = normalizer(sample)
        record.update({"status": "passed", "sample_count": 1, "redacted_shape": summarize_shape(sample, 1), "blocker": ""})
        return normalized
    except Exception as exc:
        record.update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [sanitize_scalar(str(exc))]})
        return None


def sorftime_amazon_payload(tool_name: str, keyword: str, page: int) -> dict[str, Any]:
    if tool_name == "potential_product":
        return {"searchName": keyword, "page": page, "amzSite": "US", "delivery_type": "Both"}
    return {"searchName": keyword, "page": page, "amzSite": "US"}


def amazon_search_plan_keywords() -> list[str]:
    runtime_keywords = _runtime_value("amazon_keywords", None)
    if isinstance(runtime_keywords, str) and runtime_keywords.strip():
        return [item.strip() for item in runtime_keywords.split(",") if item.strip()]
    if isinstance(runtime_keywords, list) and runtime_keywords:
        return [str(item).strip() for item in runtime_keywords if str(item).strip()]
    return list(AMAZON_KEYWORD_FALLBACKS)


def _criterion_paths(criterion: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for key in ("paths", "days_paths", "date_paths", "margin_paths", "source_price_paths", "supplier_price_paths"):
        paths.extend(str(path) for path in criterion.get(key) or [])
    return paths


def _criterion_matches_any_path(criterion: dict[str, Any], terms: tuple[str, ...]) -> bool:
    haystack = " ".join([str(criterion.get("id") or ""), *_criterion_paths(criterion)]).lower()
    return any(term in haystack for term in terms)


def _first_criterion(
    scenario: dict[str, Any],
    *,
    kind: str,
    path_terms: tuple[str, ...],
) -> dict[str, Any]:
    for criterion in scenario.get("criteria") or []:
        if criterion.get("type") == kind and _criterion_matches_any_path(criterion, path_terms):
            return criterion
    return {}


def _has_functional_reject_gate(scenario: dict[str, Any]) -> bool:
    for criterion in scenario.get("criteria") or []:
        if criterion.get("type") != "enum_any":
            continue
        if _criterion_matches_any_path(criterion, ("functional", "use_case", "aesthetic")):
            return True
    return False


def acceptance_scenario_prefilter_config(scenario: dict[str, Any] | None = None) -> dict[str, Any]:
    scenarios = active_acceptance_scenarios()
    scenario = scenario or (scenarios[0] if scenarios else {})
    monthly_sales = _first_criterion(
        scenario,
        kind="number_range",
        path_terms=("child_monthly_sales", "monthly_sales"),
    )
    listing_age = _first_criterion(
        scenario,
        kind="days_since_date_max",
        path_terms=("days_since_listing", "listed_at", "listing_age"),
    )
    variant_count = _first_criterion(
        scenario,
        kind="number_range",
        path_terms=("variant_count", "variation_count"),
    )
    functional_profile_enabled = _has_functional_reject_gate(scenario)

    child_sales_min = _runtime_value_or_default("prefilter_child_sales_min", monthly_sales.get("min"))
    child_sales_max = _runtime_value_or_default("prefilter_child_sales_max", monthly_sales.get("max"))
    listing_age_max_days = _runtime_value_or_default("prefilter_listing_age_max_days", listing_age.get("max_days"))
    variant_count_max = _runtime_value_or_default("prefilter_variant_count_max", variant_count.get("max"))
    aggregate_sales_max = _runtime_value_or_default("prefilter_aggregate_sales_max", None)
    aggregate_sales_multiplier = _coerce_config_float(
        _runtime_value("prefilter_aggregate_sales_multiplier", 4.0),
        4.0,
        0.0,
    )
    if aggregate_sales_max is None and child_sales_max is not None and aggregate_sales_multiplier > 0:
        aggregate_sales_max = dry_run.numeric(child_sales_max, default=0) * aggregate_sales_multiplier

    return {
        "strategy_id": "acceptance_scenario_prefilter_v1",
        "scenario_id": scenario.get("scenario_id"),
        "child_monthly_sales_min": child_sales_min,
        "child_monthly_sales_max": child_sales_max,
        "aggregate_monthly_sales_fallback_max": aggregate_sales_max,
        "aggregate_monthly_sales_fallback_multiplier": aggregate_sales_multiplier,
        "listing_age_prefilter_max_days": listing_age_max_days,
        "variant_count_prefilter_max": variant_count_max,
        "functional_profile_reject_skipped": functional_profile_enabled,
    }


def amazon_prefilter_for_acceptance_scenario(
    source: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> tuple[bool, list[str]]:
    config = config or acceptance_scenario_prefilter_config()
    metrics = source.get("source_metrics") or {}
    reasons: list[str] = []
    child_sales = dry_run.numeric(metrics.get("child_monthly_sales_midpoint"), default=-1)
    aggregate_sales = dry_run.numeric(metrics.get("monthly_sales"), default=-1)
    days_since_listing = metrics.get("days_since_listing")
    variant_count = metrics.get("variant_count")
    functional_status = metrics.get("functional_use_case_status")
    child_sales_min = config.get("child_monthly_sales_min")
    child_sales_max = config.get("child_monthly_sales_max")
    aggregate_sales_max = config.get("aggregate_monthly_sales_fallback_max")
    listing_age_max_days = config.get("listing_age_prefilter_max_days")
    variant_count_max = config.get("variant_count_prefilter_max")

    if child_sales >= 0 and (
        (child_sales_min is not None and child_sales < dry_run.numeric(child_sales_min, default=child_sales))
        or (child_sales_max is not None and child_sales > dry_run.numeric(child_sales_max, default=child_sales))
    ):
        reasons.append("child_monthly_sales_outside_configured_range")
    elif (
        child_sales < 0
        and aggregate_sales_max is not None
        and aggregate_sales > dry_run.numeric(aggregate_sales_max, default=aggregate_sales)
    ):
        reasons.append("aggregate_monthly_sales_too_high_before_child_sales")
    if (
        listing_age_max_days is not None
        and isinstance(days_since_listing, (int, float))
        and days_since_listing > dry_run.numeric(listing_age_max_days, default=days_since_listing)
    ):
        reasons.append("listing_age_far_above_90_days")
    if (
        variant_count_max is not None
        and isinstance(variant_count, (int, float))
        and variant_count > dry_run.numeric(variant_count_max, default=variant_count)
    ):
        reasons.append("variant_count_too_high_for_prefilter")
    if config.get("functional_profile_reject_skipped") and functional_status == "reject":
        reasons.append("functional_profile_reject")
    return not reasons, reasons


def amazon_prefilter_for_high_threshold_scenario(source: dict[str, Any]) -> tuple[bool, list[str]]:
    return amazon_prefilter_for_acceptance_scenario(source)


def same_product_search_query(source: dict[str, Any]) -> str:
    title = str(source.get("title") or "")
    brand = str((source.get("source_metrics") or {}).get("brand") or "")
    text = re.sub(r"\([^)]*\)", " ", title)
    text = re.sub(r"[,/|+\\-]", " ", text)
    drop = {
        "for",
        "with",
        "and",
        "the",
        "women",
        "men",
        "unisex",
        "new",
        "premium",
        "black",
        "blue",
        "red",
        "small",
        "large",
        "medium",
        "pack",
    }
    if brand:
        drop.add(brand.lower())
    tokens = [item for item in re.findall(r"[A-Za-z0-9]+", text.lower()) if len(item) > 2 and item not in drop]
    return " ".join(tokens[:7]) or title[:80]


def same_product_candidate_score(source: dict[str, Any], candidate: dict[str, Any]) -> int:
    source_title = str(source.get("title") or "").lower()
    candidate_title = str(pick(candidate, ("标题", "title", "name", "ProductName", "productName")) or "").lower()
    source_tokens = {item for item in re.findall(r"[a-z0-9]+", source_title) if len(item) > 3}
    candidate_tokens = {item for item in re.findall(r"[a-z0-9]+", candidate_title) if len(item) > 3}
    return len(source_tokens & candidate_tokens)


def same_product_family_match(source: dict[str, Any], candidate: dict[str, Any]) -> bool:
    source_title = str(source.get("title") or "").lower()
    source_category = str(source.get("category") or (source.get("source_metrics") or {}).get("category_leaf") or "").lower()
    candidate_title = str(pick(candidate, ("标题", "title", "name", "ProductName", "productName")) or "").lower()
    candidate_tokens = set(re.findall(r"[a-z0-9]+", candidate_title))
    if "weighted vest" in source_title or "weight vest" in source_title:
        blocked = ("hydration", "water bladder", "chest pack", "gear holder", "marathon")
        if any(term in candidate_title for term in blocked):
            return False
        return "vest" in candidate_tokens and bool(candidate_tokens & {"weight", "weighted", "rucking"})
    if "waist trimmer" in source_title or "waist trimmer" in source_category:
        blocked = (
            "hair",
            "bikini",
            "razor",
            "shaver",
            "electric",
            "ceramic",
            "blade",
            "groomer",
            "groin",
            "shorts",
            "leggings",
            "pants",
            "plastic wrap",
            "film",
            "shirt",
            "suit",
            "sweat vest",
        )
        if any(term in candidate_title for term in blocked):
            return False
        return "waist" in candidate_title and any(term in candidate_title for term in ("trimmer", "sweat", "belt", "trainer"))
    if "fanny pack" in source_title or "waist pack" in source_title or "waist packs" in source_category:
        blocked = ("dog", "pet", "seat belt", "tactical belt", "leather belt", "ratchet belt", "dress belt", "treat pouch")
        if any(term in candidate_title for term in blocked):
            return False
        return any(term in candidate_title for term in ("fanny", "waist pack", "sling", "crossbody")) and any(
            term in candidate_title for term in ("pack", "bag")
        )
    return same_product_candidate_score(source, candidate) >= 4


def seller_identity_from_raw(raw: dict[str, Any]) -> str:
    seller = pick(raw, ("sellerName", "seller_name", "卖家", "卖家名称", "店铺", "shopName", "storeName"))
    if seller:
        return f"seller:{seller}"
    asin = pick(raw, ("产品ASIN码", "asin", "ASIN", "source_product_id"))
    brand = pick(raw, ("品牌", "brand", "BrandName"))
    if asin or brand:
        return f"asin_brand_proxy:{asin or ''}:{brand or ''}"
    title = pick(raw, ("标题", "title", "ProductName", "name"))
    return f"title_proxy:{str(title)[:80]}"


def temu_competition_identity_from_raw(raw: dict[str, Any]) -> str:
    product_id = pick(raw, ("商品ID", "productId", "product_id", "goodsId", "id"))
    shop = pick(raw, ("店铺", "店铺名称", "shopName", "storeName", "sellerName"))
    title = pick(raw, ("标题", "title", "ProductName", "name", "商品标题"))
    if product_id:
        return f"temu_product:{product_id}"
    if shop and title:
        return f"temu_shop_title:{shop}:{str(title)[:80]}"
    return f"temu_title:{str(title)[:120]}"


def estimate_referral_fee_rate(source: dict[str, Any]) -> float:
    category_text = f"{source.get('category') or ''} {(source.get('source_metrics') or {}).get('category_major') or ''} {(source.get('source_metrics') or {}).get('category_leaf') or ''}".lower()
    if any(term in category_text for term in ("clothing", "shoes", "jewelry", "fashion")):
        return 0.17
    return 0.15


def calculate_live_profit_pricing(source: dict[str, Any], supplier: dict[str, Any] | None) -> dict[str, Any] | None:
    if not supplier:
        return None
    amazon_price_usd = dry_run.price_amount(source.get("price"))
    supplier_price_cny = dry_run.price_amount(supplier.get("price"))
    if amazon_price_usd <= 0 or supplier_price_cny <= 0:
        return None
    metrics = source.get("source_metrics") or {}
    usd_cny = 7.2
    fba_fee_usd = dry_run.numeric(metrics.get("fba_fee"))
    weight_lb = max(0.0, dry_run.numeric(metrics.get("weight")))
    referral_rate = estimate_referral_fee_rate(source)
    referral_fee_usd = round(amazon_price_usd * referral_rate, 2)
    supplier_cost_usd = round(supplier_price_cny / usd_cny, 2)
    inbound_shipping_usd = round(max(0.6, min(15.0, weight_lb * 1.2)), 2)
    packaging_buffer_usd = 0.5
    return_reserve_usd = round(amazon_price_usd * 0.03, 2)
    landed_product_cost_usd = round(supplier_cost_usd + inbound_shipping_usd + packaging_buffer_usd, 2)
    total_cost_usd = round(landed_product_cost_usd + fba_fee_usd + referral_fee_usd + return_reserve_usd, 2)
    net_profit_usd = round(amazon_price_usd - total_cost_usd, 2)
    net_margin = round(net_profit_usd / amazon_price_usd, 4)
    rough_margin = round((amazon_price_usd - supplier_cost_usd) / amazon_price_usd, 4)
    return {
        "source_supplier_platform": "1688",
        "model": "koko_live_net_margin_v1",
        "amazon_price_usd": round(amazon_price_usd, 2),
        "supplier_price": supplier_price_cny,
        "supplier_price_cny": supplier_price_cny,
        "supplier_cost_usd": supplier_cost_usd,
        "usd_cny": usd_cny,
        "fba_fee_usd": round(fba_fee_usd, 2),
        "referral_fee_rate": referral_rate,
        "referral_fee_usd": referral_fee_usd,
        "inbound_shipping_usd": inbound_shipping_usd,
        "packaging_buffer_usd": packaging_buffer_usd,
        "return_reserve_usd": return_reserve_usd,
        "landed_product_cost_usd": landed_product_cost_usd,
        "total_cost_usd": total_cost_usd,
        "net_profit_usd": net_profit_usd,
        "net_margin": net_margin,
        "estimated_net_margin": net_margin,
        "rough_purchase_price_margin": rough_margin,
        "evidence_quality": "modeled",
        "assumptions": {
            "supplier_price_currency": "CNY",
            "amazon_price_currency": "USD",
            "inbound_shipping_usd_per_lb": 1.2,
            "inbound_shipping_floor_usd": 0.6,
            "inbound_shipping_cap_usd": 15.0,
            "packaging_buffer_usd": packaging_buffer_usd,
            "return_reserve_rate": 0.03,
            "ads_vat_storage_not_included": True,
        },
    }


def manual_1688_review_key(source_product_id: Any, supplier_candidate_id: Any) -> str:
    return f"{source_product_id}::{supplier_candidate_id}"


def load_manual_1688_image_review_verdicts(path: Path | None = None) -> dict[str, dict[str, Any]]:
    path = path or MANUAL_1688_IMAGE_REVIEW_PATH
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    verdicts: dict[str, dict[str, Any]] = {}
    for item in payload.get("verdicts") or []:
        source_id = item.get("source_product_id")
        supplier_id = item.get("supplier_candidate_id") or item.get("offer_id")
        if not source_id or not supplier_id:
            continue
        verdicts[manual_1688_review_key(source_id, supplier_id)] = item
    return verdicts


def apply_manual_1688_image_review(
    gate: dict[str, Any],
    source: dict[str, Any],
    supplier: dict[str, Any],
    verdicts: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    verdicts = verdicts if verdicts is not None else load_manual_1688_image_review_verdicts()
    source_id = source.get("source_product_id")
    supplier_id = supplier.get("supplier_candidate_id") or supplier.get("offer_id")
    review = verdicts.get(manual_1688_review_key(source_id, supplier_id))
    if not review:
        return gate
    verdict = str(review.get("verdict") or review.get("status") or "").lower()
    if verdict not in {"pass", "reject"}:
        gate["manual_image_review"] = {
            "status": verdict or "pending",
            "source_product_id": source_id,
            "supplier_candidate_id": supplier_id,
            "evidence_path": review.get("evidence_path"),
            "reviewed_at": review.get("reviewed_at"),
            "reviewer": review.get("reviewer"),
            "note": review.get("note"),
        }
        return gate
    updated = deepcopy(gate)
    updated["manual_image_review"] = {
        "status": verdict,
        "source_product_id": source_id,
        "supplier_candidate_id": supplier_id,
        "evidence_path": review.get("evidence_path"),
        "reviewed_at": review.get("reviewed_at"),
        "reviewer": review.get("reviewer"),
        "note": review.get("note"),
    }
    if verdict == "pass":
        updated.update(
            {
                "status": "pass",
                "gate_status": "pass",
                "exact_match": True,
                "confidence": max(float(updated.get("confidence") or 0), 0.95),
                "decision_effect": "pass_allowed",
                "mismatch_reasons": [],
                "reasons": [
                    "Manual 1688 image review passed for this exact Amazon ASIN + 1688 offer pair.",
                    *[item for item in updated.get("reasons", []) if "No 1688" in str(item)],
                ],
            }
        )
    else:
        updated.update(
            {
                "status": "reject",
                "gate_status": "reject",
                "exact_match": False,
                "confidence": 0.0,
                "decision_effect": "reject_required",
                "mismatch_reasons": ["Manual 1688 image review rejected this Amazon ASIN + 1688 offer pair."],
                "reasons": ["Manual 1688 image review rejected this Amazon ASIN + 1688 offer pair."],
            }
        )
    return updated


def load_compliance_manual_review_verdicts(path: Path | None = None) -> dict[str, dict[str, Any]]:
    path = path or COMPLIANCE_MANUAL_REVIEW_PATH
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    verdicts: dict[str, dict[str, Any]] = {}
    for item in payload.get("verdicts") or []:
        source_id = item.get("source_product_id")
        if source_id:
            verdicts[str(source_id)] = item
    return verdicts


def compliance_review_status(source: dict[str, Any], verdicts: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    verdicts = verdicts if verdicts is not None else load_compliance_manual_review_verdicts()
    source_id = str(source.get("source_product_id") or "")
    review = verdicts.get(source_id)
    if not review:
        return {
            "status": "review",
            "source_product_id": source_id,
            "reason": "logo / patent / EU qualification risk has not been manually reviewed",
            "checks": [],
        }
    checks = []
    for key in ("brand_logo", "patent_design", "eu_qualification", "restricted_category"):
        value = str(review.get(key) or "pending").lower()
        checks.append({"id": key, "status": value})
    if any(item["status"] == "reject" for item in checks):
        status = "reject"
        reason = "manual compliance review rejected at least one risk dimension"
    elif all(item["status"] == "pass" for item in checks):
        status = "pass"
        reason = "manual compliance review passed logo, patent, EU qualification, and restricted-category checks"
    else:
        status = "review"
        reason = "manual compliance review is incomplete"
    return {
        "status": status,
        "source_product_id": source_id,
        "reviewer": review.get("reviewer"),
        "reviewed_at": review.get("reviewed_at"),
        "evidence_path": review.get("evidence_path"),
        "note": review.get("note"),
        "checks": checks,
        "reason": reason,
    }


def category_diversity_key(source: dict[str, Any]) -> str:
    metrics = source.get("source_metrics") or {}
    raw = (
        metrics.get("category_leaf")
        or source.get("category")
        or metrics.get("functional_use_case_reason")
        or source.get("title")
        or source.get("source_product_id")
        or ""
    )
    text = re.sub(r"（排名:\d+）", "", str(raw)).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text or "unknown"


def extract_monthly_sales_range_from_text(text: str) -> dict[str, int] | None:
    match = re.search(r"(?:子体月销量|monthly\s+sales)\s*[:：]\s*([0-9,]+)(?:\s*[-~到]\s*([0-9,]+))?", text, re.IGNORECASE)
    if not match:
        return None
    low = int(match.group(1).replace(",", ""))
    high = int((match.group(2) or match.group(1)).replace(",", ""))
    if high < low:
        low, high = high, low
    return {"min": low, "max": high, "midpoint": int(round((low + high) / 2))}


def evaluate_task_level_acceptance(
    amazon_samples: list[dict[str, Any]],
    *,
    required_product_count: int = 0,
    required_distinct_categories: int = 0,
    reject_duplicate_categories: bool = False,
) -> dict[str, Any]:
    category_map: dict[str, list[str]] = {}
    for source in amazon_samples:
        key = category_diversity_key(source)
        category_map.setdefault(key, []).append(str(source.get("source_product_id") or ""))
    duplicate_categories = {key: ids for key, ids in category_map.items() if len(ids) > 1}
    product_count = len(amazon_samples)
    distinct_count = len(category_map)
    if required_product_count and product_count < required_product_count:
        status = "blocked"
        reason = f"only {product_count} Amazon samples collected; required {required_product_count}"
    elif required_distinct_categories and distinct_count < required_distinct_categories:
        status = "reject"
        reason = f"only {distinct_count} distinct categories found; required {required_distinct_categories}"
    elif reject_duplicate_categories and duplicate_categories:
        status = "reject"
        reason = "duplicate categories found in a different-category task"
    else:
        status = "pass"
        reason = "task-level requirements are satisfied"
    return {
        "status": status,
        "reason": reason,
        "required_product_count": required_product_count,
        "actual_product_count": product_count,
        "required_distinct_categories": required_distinct_categories,
        "actual_distinct_categories": distinct_count,
        "reject_duplicate_categories": reject_duplicate_categories,
        "category_keys": [{"category_key": key, "source_product_ids": ids} for key, ids in sorted(category_map.items())],
        "duplicate_categories": duplicate_categories,
    }


def task_level_requirements_from_scenario(scenario: dict[str, Any] | None = None) -> dict[str, Any]:
    scenarios = active_acceptance_scenarios()
    scenario = scenario or (scenarios[0] if scenarios else {})
    requirements = scenario.get("task_requirements") or {}
    return {
        "scenario_id": scenario.get("scenario_id"),
        "required_product_count": _coerce_config_int(requirements.get("min_product_count", 0), 0, min_value=0),
        "required_distinct_categories": _coerce_config_int(requirements.get("min_distinct_categories", 0), 0, min_value=0),
        "reject_duplicate_categories": _coerce_config_bool(requirements.get("reject_duplicate_categories", False), False),
    }


def extract_variation_items(parsed: Any) -> list[dict[str, Any]]:
    def parse_variation_text(text: str) -> list[dict[str, Any]]:
        text_items: list[dict[str, Any]] = []
        for match in re.finditer(r"(?:子体|child(?:\s+asin)?|asin)\s*[:：]\s*([A-Z0-9]{10})", text, re.IGNORECASE):
            start = match.start()
            next_match = re.search(r"(?:子体|child(?:\s+asin)?|asin)\s*[:：]\s*[A-Z0-9]{10}", text[match.end():], re.IGNORECASE)
            end = match.end() + next_match.start() if next_match else min(len(text), match.end() + 180)
            snippet = text[start:end].strip(" ，,;\n\t")
            item = {"产品ASIN码": match.group(1).upper(), "raw_variation_text": snippet}
            sales_range = extract_monthly_sales_range_from_text(snippet)
            if sales_range:
                item["child_monthly_sales_min"] = sales_range["min"]
                item["child_monthly_sales_max"] = sales_range["max"]
                item["child_monthly_sales_midpoint"] = sales_range["midpoint"]
            text_items.append(item)
        return text_items

    if isinstance(parsed, str):
        text_items = parse_variation_text(parsed)
        if text_items:
            return text_items

    products = extract_product_dicts(parsed, max_depth=8, max_items=200)
    variation_items: list[dict[str, Any]] = []
    for raw in products:
        asin = pick(raw, ("产品ASIN码", "asin", "ASIN", "childAsin", "child_asin", "sku"))
        title = pick(raw, ("标题", "title", "name", "ProductName", "productName"))
        if asin or title:
            variation_items.append(raw)
    if variation_items:
        return variation_items

    found: list[dict[str, Any]] = []
    text_found: list[dict[str, Any]] = []

    def walk(node: Any, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            dict_items = [item for item in node if isinstance(item, dict)]
            if len(dict_items) >= 1:
                found.extend(dict_items)
            for item in node[:50]:
                walk(item, depth + 1)
        elif isinstance(node, str):
            text_found.extend(parse_variation_text(node))

    walk(parsed)
    if text_found:
        return text_found[:200]
    return found[:200]


def enrich_variant_counts(
    result: dict[str, Any],
    server: Any,
    server_cfg: dict[str, Any],
    amazon_samples: list[dict[str, Any]],
) -> None:
    record = result["variant_count_enrichment_call"]
    record.update({"attempted": bool(amazon_samples), "status": "blocked", "tool": "mcp://sorftime/product_variations"})
    if not amazon_samples:
        record["blocker"] = "no_amazon_samples"
        return
    timeout_seconds = min(
        _coerce_config_float(server_cfg.get("timeout") or DEFAULT_AMAZON_TIMEOUT_SECONDS, DEFAULT_AMAZON_TIMEOUT_SECONDS, 1),
        45.0,
    )
    enriched = 0
    for source in amazon_samples:
        asin = str(source.get("source_product_id") or "")
        query_asin = str((source.get("source_metrics") or {}).get("parent_asin") or asin)
        evidence = {
            "source_product_id": asin,
            "query_asin": query_asin,
            "status": "blocked",
            "variant_count": None,
            "evidence_quality": "verified",
            "variation_previews": [],
            "warnings": [],
        }
        if not query_asin:
            evidence.update({"blocker": "missing_asin"})
            result["variant_count_enrichment"].append(evidence)
            continue
        record["call_count"] += 1
        result["live_network_called"] = True
        try:
            parsed = call_sorftime(server, "product_variations", {"asin": query_asin, "amzSite": "US"}, timeout_seconds)
            items = extract_variation_items(parsed)
            identities: dict[str, dict[str, Any]] = {}
            for raw in items:
                identity = str(pick(raw, ("产品ASIN码", "asin", "ASIN", "childAsin", "child_asin", "sku")) or pick(raw, ("标题", "title", "name", "ProductName", "productName")) or "")
                if not identity:
                    continue
                identities.setdefault(identity, raw)
            count = len(identities)
            if count == 0:
                evidence.update(
                    {
                        "status": "blocked",
                        "blocker": "product_variations_returned_no_child_items",
                        "redacted_shape": summarize_shape(parsed, 1),
                    }
                )
                result["variant_count_enrichment"].append(evidence)
                continue
            metrics = source.setdefault("source_metrics", {})
            source_child = identities.get(asin)
            metrics["variant_count"] = count
            metrics["variant_count_evidence_quality"] = "verified"
            metrics["variant_count_method"] = "sorftime_product_variations"
            if source_child:
                child_sales = pick(source_child, ("child_monthly_sales_midpoint", "子体月销量", "monthly_sales", "monthlySales"))
                child_sales_min = pick(source_child, ("child_monthly_sales_min",))
                child_sales_max = pick(source_child, ("child_monthly_sales_max",))
                if child_sales is not None:
                    metrics["child_monthly_sales_midpoint"] = int(dry_run.numeric(child_sales))
                    metrics["child_monthly_sales_min"] = int(dry_run.numeric(child_sales_min, metrics["child_monthly_sales_midpoint"]))
                    metrics["child_monthly_sales_max"] = int(dry_run.numeric(child_sales_max, metrics["child_monthly_sales_midpoint"]))
                    metrics["child_monthly_sales_evidence_quality"] = "verified"
                    metrics["child_monthly_sales_method"] = "sorftime_product_variations"
                else:
                    metrics["child_monthly_sales_evidence_quality"] = "missing"
                    metrics["child_monthly_sales_method"] = "sorftime_product_variations_no_sales_for_source_child"
            else:
                metrics["child_monthly_sales_evidence_quality"] = "missing"
                metrics["child_monthly_sales_method"] = "source_asin_not_found_in_product_variations"
            evidence.update(
                {
                    "status": "verified",
                    "variant_count": count,
                    "source_child_monthly_sales": {
                        "found_source_child": bool(source_child),
                        "midpoint": metrics.get("child_monthly_sales_midpoint"),
                        "min": metrics.get("child_monthly_sales_min"),
                        "max": metrics.get("child_monthly_sales_max"),
                        "evidence_quality": metrics.get("child_monthly_sales_evidence_quality"),
                    },
                    "variation_previews": [
                        {
                            "identity": identity,
                            "title": sanitize_scalar(pick(raw, ("标题", "title", "name", "ProductName", "productName"))),
                            "child_monthly_sales_midpoint": pick(raw, ("child_monthly_sales_midpoint",)),
                        }
                        for identity, raw in list(identities.items())[:5]
                    ],
                    "redacted_shape": summarize_shape(parsed, 1),
                }
            )
            enriched += 1
        except Exception as exc:
            evidence.update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [sanitize_scalar(str(exc))]})
            record["warnings"].append(f"{asin}:variant_count_enrichment_blocked:{type(exc).__name__}")
        result["variant_count_enrichment"].append(evidence)
        if _runtime_budget_exceeded(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
    record.update(
        {
            "status": "passed" if enriched else "blocked",
            "sample_count": enriched,
            "candidate_count": sum(int(item.get("variant_count") or 0) for item in result["variant_count_enrichment"]),
            "blocker": "" if enriched else "no_variant_counts",
            "redacted_shape": safe_preview(result["variant_count_enrichment"]),
        }
    )


def enrich_temu_competition_counts(
    result: dict[str, Any],
    server: Any,
    server_cfg: dict[str, Any],
    tool_name: str,
    amazon_samples: list[dict[str, Any]],
) -> None:
    record = result["temu_competition_enrichment_call"]
    record.update({"attempted": bool(amazon_samples), "status": "blocked", "tool": f"mcp://sorftime/{tool_name}"})
    if not amazon_samples:
        record["blocker"] = "no_amazon_samples"
        return
    timeout_seconds = min(
        _coerce_config_float(server_cfg.get("timeout") or DEFAULT_AMAZON_TIMEOUT_SECONDS, DEFAULT_AMAZON_TIMEOUT_SECONDS, 1),
        45.0,
    )
    enriched = 0
    for source in amazon_samples:
        source_id = str(source.get("source_product_id") or "")
        query = same_product_search_query(source)
        evidence = {
            "source_product_id": source_id,
            "query": query,
            "status": "blocked",
            "candidate_count": 0,
            "same_product_candidate_count": 0,
            "temu_competition_count_estimated": None,
            "evidence_quality": "estimated",
            "identity_basis": "temu_product_id_or_shop_title_proxy",
            "warnings": [],
        }
        record["call_count"] += 1
        result["live_network_called"] = True
        try:
            if tool_name == "temu_product_search_from_name":
                payload = {"name": query, "page": 1, "site": "US"}
            else:
                payload = {"productId": query, "page": 1, "site": "US"}
            parsed = call_sorftime(server, tool_name, payload, timeout_seconds)
            products = extract_product_dicts(parsed, max_items=30)
            evidence["candidate_count"] = len(products)
            identities: set[str] = set()
            same_product_previews: list[dict[str, Any]] = []
            for raw in products:
                score = same_product_candidate_score(source, raw)
                if score < 3 or not same_product_family_match(source, raw):
                    continue
                identity = temu_competition_identity_from_raw(raw)
                identities.add(identity)
                same_product_previews.append(
                    {
                        "title": sanitize_scalar(pick(raw, ("标题", "title", "ProductName", "name", "商品标题"))),
                        "price": sanitize_scalar(pick(raw, ("价格", "price", "salePrice", "商品价格"))),
                        "identity": sanitize_scalar(identity),
                        "score": score,
                    }
                )
            estimate = len(identities)
            metrics = source.setdefault("source_metrics", {})
            metrics["temu_competition_count_estimated"] = estimate
            metrics["temu_competition_count_evidence_quality"] = "estimated"
            metrics["temu_competition_count_method"] = "sorftime_temu_same_product_search"
            evidence.update(
                {
                    "status": "estimated",
                    "same_product_candidate_count": len(same_product_previews),
                    "temu_competition_count_estimated": estimate,
                    "same_product_previews": same_product_previews[:5],
                    "manual_review_guidance": "Estimated Temu competition count is a review-only signal until Sorftime returns strict same-product seller/listing fields.",
                }
            )
            metrics["temu_competition_count_evidence"] = deepcopy(evidence)
            enriched += 1
        except Exception as exc:
            evidence.update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [sanitize_scalar(str(exc))]})
            record["warnings"].append(f"{source_id}:temu_competition_enrichment_blocked:{type(exc).__name__}")
        result["temu_competition_enrichment"].append(evidence)
        if _runtime_budget_exceeded(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
    record.update(
        {
            "status": "passed" if enriched else "blocked",
            "sample_count": enriched,
            "candidate_count": sum(int(item.get("temu_competition_count_estimated") or 0) for item in result["temu_competition_enrichment"]),
            "blocker": "" if enriched else "no_temu_competition_estimates",
            "redacted_shape": safe_preview(result["temu_competition_enrichment"]),
        }
    )


def enrich_same_product_seller_counts(
    result: dict[str, Any],
    server: Any,
    server_cfg: dict[str, Any],
    tool_name: str,
    amazon_samples: list[dict[str, Any]],
) -> None:
    record = result["seller_count_enrichment_call"]
    record.update({"attempted": bool(amazon_samples), "status": "blocked", "tool": f"mcp://sorftime/{tool_name}"})
    if not amazon_samples:
        record["blocker"] = "no_amazon_samples"
        return
    timeout_seconds = min(
        _coerce_config_float(server_cfg.get("timeout") or DEFAULT_AMAZON_TIMEOUT_SECONDS, DEFAULT_AMAZON_TIMEOUT_SECONDS, 1),
        45.0,
    )
    enriched = 0
    for source in amazon_samples:
        source_id = str(source.get("source_product_id") or "")
        query = same_product_search_query(source)
        evidence = {
            "source_product_id": source_id,
            "query": query,
            "status": "blocked",
            "candidate_count": 0,
            "same_product_candidate_count": 0,
            "same_product_seller_count_estimated": None,
            "evidence_quality": "estimated",
            "identity_basis": "seller_name_or_asin_brand_proxy",
            "warnings": [],
        }
        record["call_count"] += 1
        result["live_network_called"] = True
        try:
            parsed = call_sorftime(server, tool_name, sorftime_amazon_payload(tool_name, query, 1), timeout_seconds)
            products = extract_product_dicts(parsed, max_items=20)
            evidence["candidate_count"] = len(products)
            identities: set[str] = set()
            same_product_previews: list[dict[str, Any]] = []
            for raw in products:
                asin = str(pick(raw, ("产品ASIN码", "asin", "ASIN", "source_product_id")) or "")
                if asin and asin == source_id:
                    continue
                score = same_product_candidate_score(source, raw)
                if score < 3 or not same_product_family_match(source, raw):
                    continue
                identity = seller_identity_from_raw(raw)
                identities.add(identity)
                same_product_previews.append(
                    {
                        "asin": asin,
                        "title": sanitize_scalar(pick(raw, ("标题", "title", "ProductName", "name"))),
                        "brand": sanitize_scalar(pick(raw, ("品牌", "brand", "BrandName"))),
                        "seller_identity": sanitize_scalar(identity),
                        "score": score,
                    }
                )
            estimate = len(identities)
            metrics = source.setdefault("source_metrics", {})
            metrics["same_product_seller_count_estimated"] = estimate
            metrics["same_product_seller_count_evidence_quality"] = "estimated"
            metrics["same_product_seller_count_method"] = "sorftime_amazon_same_product_search"
            evidence.update(
                {
                    "status": "estimated",
                    "same_product_candidate_count": len(same_product_previews),
                    "same_product_seller_count_estimated": estimate,
                    "same_product_previews": same_product_previews[:5],
                    "manual_review_guidance": "Estimated Amazon seller count is counted from same-product search identities; use as review-only evidence until strict seller_count is returned.",
                }
            )
            metrics["same_product_seller_count_evidence"] = deepcopy(evidence)
            enriched += 1
        except Exception as exc:
            evidence.update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [sanitize_scalar(str(exc))]})
            record["warnings"].append(f"{source_id}:seller_count_enrichment_blocked:{type(exc).__name__}")
        result["seller_count_enrichment"].append(evidence)
        if _runtime_budget_exceeded(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
    record.update(
        {
            "status": "passed" if enriched else "blocked",
            "sample_count": enriched,
            "candidate_count": sum(int(item.get("same_product_seller_count_estimated") or 0) for item in result["seller_count_enrichment"]),
            "blocker": "" if enriched else "no_seller_count_estimates",
            "redacted_shape": safe_preview(result["seller_count_enrichment"]),
        }
    )


def run_sorftime_amazon_samples(
    result: dict[str, Any],
    server: Any,
    server_cfg: dict[str, Any],
    tool_name: str,
) -> list[dict[str, Any]]:
    with _stage_timer(result, "sorftime_search"):
        record = result["sorftime_amazon_call"]
        sample_limit = _coerce_config_int(_runtime_value("amazon_sample_limit", AMAZON_SAMPLE_LIMIT), AMAZON_SAMPLE_LIMIT, min_value=1)
        supplier_pages = _runtime_value("amazon_pages", list(AMAZON_PAGE_RANGE))
        timeout_seconds = _coerce_config_float(server_cfg.get("timeout") or DEFAULT_AMAZON_TIMEOUT_SECONDS, DEFAULT_AMAZON_TIMEOUT_SECONDS, 1)

        record.update({"attempted": True, "status": "blocked", "tool": f"mcp://sorftime/{tool_name}"})
        samples: list[dict[str, Any]] = []
        fallback_samples: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        keywords = amazon_search_plan_keywords()
        prefilter_config = acceptance_scenario_prefilter_config()
        result["amazon_search_strategy"] = {
            "strategy_id": "acceptance_scenario_driven_search_v1",
            "keyword_count": len(keywords),
            "keywords": keywords,
            "prefilter": prefilter_config,
        }
        for keyword in keywords:
            for page in supplier_pages:
                if len(samples) >= sample_limit:
                    break
                attempt = {
                    "keyword": keyword,
                    "page": page,
                    "status": "blocked",
                    "extracted_count": 0,
                    "accepted_count": 0,
                    "prefilter_rejected_count": 0,
                    "prefilter_reject_reasons": {},
                    "fallback_buffered_count": 0,
                    "blocker": "",
                }
                result["amazon_attempts"].append(attempt)
                record["call_count"] += 1
                result["live_network_called"] = True
                try:
                    parsed = call_sorftime(server, tool_name, sorftime_amazon_payload(tool_name, keyword, page), timeout_seconds)
                    products = extract_product_dicts(parsed)
                    attempt["extracted_count"] = len(products)
                    if products and not record["redacted_shape"]:
                        record["redacted_shape"] = summarize_shape(products[: min(len(products), 3)], 1)
                    for raw in products:
                        if len(samples) >= sample_limit:
                            break
                        try:
                            normalized = normalize_amazon_live(raw)
                        except Exception as exc:
                            record["warnings"].append(f"amazon_normalization_skipped:{type(exc).__name__}")
                            continue
                        if not normalized.get("image_url"):
                            record["warnings"].append(f"amazon_sample_skipped_missing_image:{normalized.get('source_product_id')}")
                            continue
                        sample_id = str(normalized.get("source_product_id") or normalized.get("product_url") or normalized.get("title"))
                        if sample_id in seen_ids:
                            continue
                        seen_ids.add(sample_id)
                        normalized["live_search_keyword"] = keyword
                        normalized["live_search_page"] = page
                        prefilter_pass, prefilter_reasons = amazon_prefilter_for_acceptance_scenario(
                            normalized,
                            prefilter_config,
                        )
                        normalized["search_prefilter"] = {
                            "status": "pass" if prefilter_pass else "reject",
                            "reasons": prefilter_reasons,
                            "config": prefilter_config,
                        }
                        if not prefilter_pass:
                            attempt["prefilter_rejected_count"] += 1
                            for reason in prefilter_reasons:
                                attempt["prefilter_reject_reasons"][reason] = attempt["prefilter_reject_reasons"].get(reason, 0) + 1
                            if len(fallback_samples) < sample_limit:
                                fallback_samples.append(normalized)
                                attempt["fallback_buffered_count"] += 1
                            continue
                        samples.append(normalized)
                        attempt["accepted_count"] += 1
                    attempt["status"] = "passed" if attempt["accepted_count"] else "no_new_samples"
                except Exception as exc:
                    attempt.update({"status": "blocked", "blocker": type(exc).__name__})
                    record["warnings"].append(sanitize_scalar(str(exc)))
                    continue
            if len(samples) >= sample_limit:
                break
        if len(samples) < sample_limit and fallback_samples:
            for fallback in fallback_samples:
                if len(samples) >= sample_limit:
                    break
                samples.append(fallback)
        record.update(
            {
                "status": "passed" if samples else "blocked",
                "sample_count": len(samples),
                "candidate_count": len(samples),
                "blocker": "" if samples else "no_recognizable_amazon_samples",
            }
        )
        result["amazon_sample_count"] = len(samples)
        return samples


def run_1688_live_recall_for_samples(
    result: dict[str, Any],
    amazon_samples: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    with _stage_timer(result, "supplier_recall"):
        record = result["supplier_recall_call"]
        record["attempted"] = True

        worker_limit = min(MAX_SUPPLIER_WORKERS, max(1, _coerce_config_int(_runtime_value("supplier_workers", DEFAULT_SUPPLIER_WORKERS), DEFAULT_SUPPLIER_WORKERS)))
        supplier_candidate_limit = _coerce_config_int(
            _runtime_value("supplier_candidate_limit", SUPPLIER_CANDIDATE_LIMIT),
            SUPPLIER_CANDIDATE_LIMIT,
        )
        supplier_timeout = _coerce_config_float(
            _runtime_value("supplier_timeout", DEFAULT_SUPPLIER_TIMEOUT_SECONDS),
            DEFAULT_SUPPLIER_TIMEOUT_SECONDS,
        )

        record["call_count"] = 0
        per_source: dict[str, list[dict[str, Any]]] = {}
        total_candidates = 0
        recall_cache_by_sample_image: dict[str, dict[str, Any]] = {}
        recall_cache_lock = threading.Lock()
        recall_cache_key_locks: dict[str, threading.Lock] = {}

        def _normalize_response_for_sample(sample: dict[str, Any], response: dict[str, Any], cache_hit: bool = False) -> dict[str, Any]:
            sample_id = str(sample.get("source_product_id") or "")
            evidence = {
                "source_product_id": sample_id,
                "source_title": sample.get("title"),
                "source_image_url": sample.get("image_url"),
                "supplier_candidate_count": 0,
                "decision": "blocked",
                "blocker": "",
            }
            if cache_hit:
                evidence.setdefault("warnings", []).append("1688_image_search_cache_hit")
            candidates = response.get("candidates") or []
            response_warnings = response.get("warnings") or []
            if response_warnings:
                evidence.setdefault("warnings", []).extend(sanitize_scalar(item) for item in response_warnings)
                evidence["blocker"] = sanitize_scalar(response.get("blocker") or "")
            normalized: list[dict[str, Any]] = []
            for candidate in candidates[:supplier_candidate_limit]:
                try:
                    supplier = normalize_1688_supplier_candidate(candidate)
                    supplier["offer_id"] = supplier["supplier_candidate_id"]
                    supplier["source_product_id"] = sample_id
                    supplier["identity_fingerprint"] = infer_supplier_identity(supplier)
                    normalized.append(supplier)
                except Exception as exc:
                    evidence.setdefault("warnings", []).append(f"{sample_id}:candidate_normalization_skipped:{type(exc).__name__}")
            evidence["supplier_candidate_count"] = len(normalized)
            if response.get("status") == "completed" and normalized:
                evidence["decision"] = "recalled"
            else:
                evidence["decision"] = str(response.get("status") or "blocked")
                evidence["blocker"] = sanitize_scalar(response.get("blocker") or "no_supplier_candidates")
            return {
                "sample_id": sample_id,
                "evidence": evidence,
                "normalized": normalized,
                "status": response.get("status") or "",
            }

        def _fetch_for_sample(sample: dict[str, Any]) -> dict[str, Any]:
            sample_id = str(sample.get("source_product_id") or "")
            image_url = str(sample.get("image_url") or "")
            cache_key = f"{sample_id}:{image_url}"
            with recall_cache_lock:
                cached_item = recall_cache_by_sample_image.get(cache_key)
                cache_key_lock = recall_cache_key_locks.setdefault(cache_key, threading.Lock())
            if cached_item is not None:
                item = deepcopy(cached_item)
                item.setdefault("evidence", {}).setdefault("warnings", []).append("1688_image_search_cache_hit")
                return item
            if not image_url:
                warning = f"1688_recall_skipped_missing_amazon_image:{sample_id}"
                evidence = {
                    "source_product_id": sample_id,
                    "source_title": sample.get("title"),
                    "source_image_url": sample.get("image_url"),
                    "supplier_candidate_count": 0,
                    "decision": "blocked",
                    "blocker": "missing_amazon_image_for_1688_image_search",
                }
                item = {"sample_id": sample_id, "evidence": evidence, "normalized": []}
                with recall_cache_lock:
                    record["warnings"].append(warning)
                    recall_cache_by_sample_image[cache_key] = deepcopy(item)
                return item
            with cache_key_lock:
                with recall_cache_lock:
                    cached_item = recall_cache_by_sample_image.get(cache_key)
                if cached_item is not None:
                    item = deepcopy(cached_item)
                    item.setdefault("evidence", {}).setdefault("warnings", []).append("1688_image_search_cache_hit")
                    return item
                try:
                    response = search_1688_by_image_impl(
                        image_url=image_url,
                        max_candidates=supplier_candidate_limit,
                        timeout_seconds=supplier_timeout,
                        mode="api",
                    )
                    with recall_cache_lock:
                        record["call_count"] += 1
                except Exception as exc:
                    response = {
                        "status": "error",
                        "candidates": [],
                        "blocker": type(exc).__name__,
                        "warnings": [sanitize_scalar(str(exc))],
                    }
                    with recall_cache_lock:
                        record["call_count"] += 1
                cached_response = {
                    "status": response.get("status") or "",
                    "candidates": deepcopy(response.get("candidates") or []),
                    "blocker": sanitize_scalar(response.get("blocker") or ""),
                    "warnings": [sanitize_scalar(item) for item in (response.get("warnings") or [])],
                }
                item = _normalize_response_for_sample(sample, cached_response, cache_hit=False)
                with recall_cache_lock:
                    recall_cache_by_sample_image[cache_key] = deepcopy(item)
                return item

        task_futures: dict[Any, dict[str, Any]] = {}
        result_index: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] = {}
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=worker_limit)
        executor_shutdown = False

        def _shutdown_supplier_executor(wait: bool, cancel_futures: bool = False) -> None:
            nonlocal executor_shutdown
            if executor_shutdown:
                return
            if cancel_futures:
                for pending in task_futures:
                    if not pending.done():
                        pending.cancel()
            try:
                executor.shutdown(wait=wait, cancel_futures=cancel_futures)
            except TypeError:
                executor.shutdown(wait=wait)
            executor_shutdown = True

        try:
            for sample in amazon_samples:
                task_futures[executor.submit(_fetch_for_sample, sample)] = sample
            for future in concurrent.futures.as_completed(task_futures):
                sample = task_futures[future]
                sample_id = str(sample.get("source_product_id") or "")
                result_item = future.result()
                evidence = result_item.get("evidence", {})
                normalized = result_item.get("normalized", [])
                if evidence.get("warnings"):
                    for message in evidence.get("warnings") or []:
                        record["warnings"].append(str(message))
                result["live_network_called"] = True
                per_source[sample_id] = normalized
                total_candidates += len(normalized)
                if normalized and not record["redacted_shape"]:
                    record["redacted_shape"] = summarize_shape(normalized[0], 1)
                if response_status := result_item.get("status"):
                    if response_status != "completed" and not evidence.get("blocker"):
                        evidence["blocker"] = response_status
                result_index[sample_id] = (evidence, normalized)
                if _runtime_budget_exceeded(result):
                    _shutdown_supplier_executor(wait=False, cancel_futures=True)
                    raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
        finally:
            if not executor_shutdown:
                _shutdown_supplier_executor(wait=True)

        for sample in amazon_samples:
            sample_id = str(sample.get("source_product_id") or "")
            matched = result_index.get(sample_id)
            if not matched:
                evidence = {
                    "source_product_id": sample_id,
                    "source_title": sample.get("title"),
                    "source_image_url": sample.get("image_url"),
                    "supplier_candidate_count": 0,
                    "decision": "blocked",
                    "blocker": "supplier_worker_unexpected_error",
                }
            else:
                evidence = matched[0]
            result["per_sample_evidence"].append(evidence)

        record.update(
            {
                "status": "passed" if total_candidates else "blocked",
                "candidate_count": total_candidates,
                "sample_count": sum(1 for item in per_source.values() if item),
                "blocker": "" if total_candidates else "no_1688_candidates_for_amazon_samples",
            }
        )
        if not record["redacted_shape"]:
            record["redacted_shape"] = safe_preview({"per_sample_evidence": result["per_sample_evidence"]})
        return per_source


def safe_file_stem(*parts: Any) -> str:
    raw = "_".join(str(part or "unknown") for part in parts)
    safe = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in raw)
    return safe[:120] or uuid.uuid4().hex[:12]


def download_live_image(url: str, role: str, identity: str) -> dict[str, Any]:
    evidence = {
        "role": role,
        "url": sanitize_scalar(url),
        "download_status": "not_attempted",
        "local_path": "",
        "content_type": "",
        "bytes": 0,
        "blocker": "",
    }
    if not url or not str(url).startswith(("http://", "https://")):
        evidence.update({"download_status": "blocked", "blocker": "missing_or_non_http_image_url"})
        return evidence

    cache_key = str(url)
    with _IMAGE_DOWNLOAD_CACHE_LOCK:
        cached = _IMAGE_DOWNLOAD_CACHE.get(cache_key)
        if cached is not None:
            cached = deepcopy(cached)
            cached["role"] = role
            cached["url"] = sanitize_scalar(url)
            return cached
        lock = _IMAGE_DOWNLOAD_LOCKS.setdefault(cache_key, threading.Lock())

    with lock:
        with _IMAGE_DOWNLOAD_CACHE_LOCK:
            cached = _IMAGE_DOWNLOAD_CACHE.get(cache_key)
            if cached is not None:
                cached = deepcopy(cached)
                cached["role"] = role
                cached["url"] = sanitize_scalar(url)
                return cached

        LIVE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            timeout = _coerce_config_float(_runtime_value("image_fetch_timeout", 25.0), 25.0)
            with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(timeout)) as client:
                resp = client.get(str(url), headers={"user-agent": "Mozilla/5.0 KokoLiveEvidence/1.0"})
                if resp.status_code in {401, 403, 429}:
                    evidence.update({"download_status": "blocked", "blocker": f"http_{resp.status_code}"})
                    return evidence
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").split(";", 1)[0].lower()
                ext = ".jpg"
                if "png" in content_type:
                    ext = ".png"
                elif "webp" in content_type:
                    ext = ".webp"
                elif "gif" in content_type:
                    ext = ".gif"
                digest = hashlib.sha1(str(url).encode("utf-8")).hexdigest()[:12]
                path = LIVE_IMAGE_DIR / f"{role}_{digest}{ext}"
                path.write_bytes(resp.content)
                evidence.update(
                    {
                        "download_status": "downloaded",
                        "local_path": str(path.relative_to(HERE)),
                        "content_type": content_type,
                        "bytes": len(resp.content),
                    }
                )
                cached = deepcopy(evidence)
                cached["role"] = role
                cached["url"] = str(url)
                with _IMAGE_DOWNLOAD_CACHE_LOCK:
                    _IMAGE_DOWNLOAD_CACHE[cache_key] = cached
                return evidence
        except Exception as exc:
            evidence.update({"download_status": "blocked", "blocker": type(exc).__name__})
            return evidence


def live_evidence_mode(source_image: dict[str, Any], supplier_image: dict[str, Any]) -> str:
    if source_image.get("download_status") == "downloaded" and supplier_image.get("download_status") == "downloaded":
        return "live_image_downloaded"
    if source_image.get("url") and supplier_image.get("url"):
        return "live_image_url_only"
    return "blocked_image_download"


def write_live_contact_sheet(
    source: dict[str, Any],
    supplier: dict[str, Any] | None,
    source_image: dict[str, Any],
    supplier_image: dict[str, Any],
    gate: dict[str, Any],
) -> str:
    LIVE_CONTACT_SHEET_DIR.mkdir(parents=True, exist_ok=True)
    supplier_id = supplier.get("supplier_candidate_id") if supplier else "no_supplier"
    path = LIVE_CONTACT_SHEET_DIR / f"{safe_file_stem(source.get('source_product_id'), supplier_id)}.html"

    def img_ref(evidence: dict[str, Any]) -> str:
        local = evidence.get("local_path")
        if local:
            return escape(str((HERE / local).resolve()))
        return escape(str(evidence.get("url") or ""))

    rows = [
        "<!doctype html><meta charset='utf-8'>",
        "<title>Koko live image evidence</title>",
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.panel{border:1px solid #d1d5db;padding:12px}.panel img{max-width:100%;max-height:420px;object-fit:contain;background:#f9fafb}.meta{font-size:12px;white-space:pre-wrap}</style>",
        f"<h1>Koko live evidence: {escape(str(source.get('source_product_id')))}</h1>",
        f"<p>Supplier: {escape(str(supplier_id))} | exact gate: {escape(str(gate.get('gate_status')))}</p>",
        "<div class='grid'>",
        "<section class='panel'><h2>Amazon source</h2>",
        f"<img src='{img_ref(source_image)}' alt='Amazon source image'>",
        f"<p class='meta'>{escape(json.dumps(source_image, ensure_ascii=False, indent=2))}</p></section>",
        "<section class='panel'><h2>1688 supplier</h2>",
        f"<img src='{img_ref(supplier_image)}' alt='1688 supplier image'>",
        f"<p class='meta'>{escape(json.dumps(supplier_image, ensure_ascii=False, indent=2))}</p></section>",
        "</div>",
        f"<pre>{escape(json.dumps(gate.get('reasons') or gate.get('mismatch_reasons') or [], ensure_ascii=False, indent=2))}</pre>",
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return str(path.relative_to(HERE))


def build_live_visual_evidence(source: dict[str, Any], supplier: dict[str, Any] | None, gate: dict[str, Any]) -> dict[str, Any]:
    source_image = download_live_image(str(source.get("image_url") or ""), "amazon_source", str(source.get("source_product_id") or "source"))
    supplier_image = download_live_image(str((supplier or {}).get("image_url") or ""), "supplier_1688", str((supplier or {}).get("supplier_candidate_id") or "supplier"))
    mode = live_evidence_mode(source_image, supplier_image)
    contact_sheet_path = write_live_contact_sheet(source, supplier, source_image, supplier_image, gate)
    if mode == "live_image_downloaded":
        visual_gate_status = gate.get("gate_status") or "review"
        mismatch = gate.get("mismatch_reasons") or []
    elif mode == "live_image_url_only":
        visual_gate_status = "review"
        mismatch = ["Live image URLs were captured, but one or more images could not be downloaded; automatic pass is blocked."]
    else:
        visual_gate_status = "reject"
        mismatch = ["Live image evidence is missing or blocked; automatic pass is blocked."]
    return {
        "source_image_ref": source_image.get("local_path") or source_image.get("url"),
        "supplier_image_ref": supplier_image.get("local_path") or supplier_image.get("url"),
        "source_image_download": source_image,
        "supplier_image_download": supplier_image,
        "contact_sheet_path": contact_sheet_path,
        "visual_checks": gate.get("identity_checks") or [],
        "visual_mismatch_reasons": mismatch,
        "visual_gate_status": visual_gate_status,
        "evidence_mode": mode,
        "no_live_image_fetch": False,
    }


def build_live_pair_decision(source: dict[str, Any], supplier: dict[str, Any], result: dict[str, Any] | None = None) -> dict[str, Any]:
    normalized = dry_run.apply_listing_policy(source)
    score = dry_run.score_amazon_listing_candidate(normalized)
    risk_scan = dry_run.scan_title_risk(normalized.get("title", ""))
    gate = dry_run.exact_same_product_gate(normalized, supplier)
    gate = apply_manual_1688_image_review(gate, normalized, supplier)
    compliance_review = compliance_review_status(normalized)
    skip_visual = _coerce_config_bool(_runtime_value("skip_visual_evidence", False), False)
    if result is not None and _runtime_budget_exceeded(result):
        raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
    if result is not None and not skip_visual:
        visual_timer = _stage_timer(result, "visual_evidence")
    else:
        visual_timer = nullcontext()
    with visual_timer:
        if skip_visual:
            visual_evidence = {
                "source_image_ref": normalized.get("image_url", ""),
                "supplier_image_ref": supplier.get("image_url", "") if supplier else "",
                "contact_sheet_path": "",
                "visual_checks": [],
                "visual_mismatch_reasons": ["live_visual_evidence_skipped_for_speed_mode"],
                "visual_gate_status": "not_evaluated",
                "evidence_mode": "live_image_url_only",
                "no_live_image_fetch": True,
            }
            gate["visual_evidence"] = visual_evidence
        else:
            visual_evidence = build_live_visual_evidence(normalized, supplier, gate)
            gate["visual_evidence"] = visual_evidence
    pricing = calculate_live_profit_pricing(normalized, supplier)
    supplier_id = supplier.get("supplier_candidate_id") or supplier.get("offer_id") or ""
    decision = {
        "decision_id": f"decision-{normalized['source_product_id']}-{supplier_id}",
        "source_product_id": normalized["source_product_id"],
        "source_platform": "amazon",
        "supplier_candidate_id": supplier_id,
        "listing_policy": normalized["listing_policy"],
        "listing_allowed": normalized["listing_allowed"],
        "collection_eligibility": normalized["collection_eligibility"],
        "risk_scan": risk_scan,
        "compliance_review": compliance_review,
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
        "evidence_mode": "live_network_fetch_with_live_image_evidence",
    }
    decision["acceptance_gates"] = {}
    for scenario in active_acceptance_scenarios():
        scenario_gate = evaluate_acceptance_gate(
            source=normalized,
            supplier=supplier,
            decision={"exact_same_product_gate": gate, "pricing": pricing or {}},
            scenario=scenario,
            context={
                "temu_competition_count": supplier.get("temu_competition_count") if supplier else None,
                "visual_ip_logo_patent_review": compliance_review.get("status"),
            },
        )
        decision["acceptance_gates"][scenario["scenario_id"]] = scenario_gate
    decision["acceptance_gate_summary"] = summarize_acceptance_gates(decision["acceptance_gates"])
    if risk_scan["matched"]:
        decision.update(
            {
                "decision": "review_to_user_confirm",
                "collection_eligibility": "needs_review",
                "reasons": ["High-risk exclusion keyword matched; product cannot auto-pass.", *score["reasons"]],
                "next_action": "human_risk_review",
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
        gate.get("gate_status") == "pass"
        and visual_evidence["visual_gate_status"] == "pass"
        and visual_evidence["evidence_mode"] == "live_image_downloaded"
        and pricing
        and score["score"] >= 75
        and not dry_run.pass_blocking_risk_flags(score["risk_flags"])
        and decision["acceptance_gate_summary"]["status"] == "pass"
    ):
        decision.update(
            {
                "decision": "pass",
                "reasons": ["Live Amazon source, live 1688 supplier, pricing, risk scan, and exact visual gate passed.", *score["reasons"]],
                "next_action": "dianxiaomi_safe_handoff",
                "queue_eligible": True,
                "operational_judgment": "推荐采集",
            }
        )
    elif (
        gate.get("gate_status") == "pass"
        and visual_evidence["visual_gate_status"] == "pass"
        and decision["acceptance_gate_summary"]["status"] != "pass"
    ):
        status = decision["acceptance_gate_summary"]["status"]
        decision.update(
            {
                "decision": "blocked" if status == "blocked" else "reject" if status == "reject" else "review_to_user_confirm",
                "collection_eligibility": "blocked" if status == "blocked" else "not_eligible" if status == "reject" else "needs_review",
                "reasons": [
                    "Active acceptance scenario did not pass; Koko cannot promote this item into collection.",
                    *decision["acceptance_gate_summary"]["reasons"],
                    *score["reasons"],
                ],
                "next_action": "collect_more_evidence" if status == "blocked" else "do_not_collect" if status == "reject" else "manual_review_before_collection",
                "operational_judgment": "阻塞" if status == "blocked" else "放弃" if status == "reject" else "人工复核",
            }
        )
    elif supplier and pricing and normalized.get("listing_allowed"):
        decision.update(
            {
                "decision": "review_to_user_confirm",
                "collection_eligibility": "needs_review",
                "reasons": [*gate.get("reasons", []), *visual_evidence.get("visual_mismatch_reasons", []), *score["reasons"]],
                "next_action": "manual_review_before_collection",
                "operational_judgment": "人工复核",
            }
        )
    else:
        decision.update(
            {
                "decision": "reject",
                "collection_eligibility": "not_eligible",
                "reasons": [*gate.get("reasons", []), *score["reasons"]],
                "next_action": "do_not_collect",
                "operational_judgment": "放弃",
            }
        )
    return decision


def build_decisions(
    amazon_samples: list[dict[str, Any]],
    temu: dict[str, Any] | None,
    suppliers_by_source: dict[str, list[dict[str, Any]]],
    result: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    decisions: list[dict[str, Any]] = []
    decision_timer = _stage_timer(result, "decision_build") if result is not None else nullcontext()
    with decision_timer:
        for amazon in amazon_samples:
            if result is not None and _runtime_budget_exceeded(result):
                raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
            sample_id = str(amazon.get("source_product_id") or "")
            suppliers = suppliers_by_source.get(sample_id) or []
            if not suppliers:
                decision = dry_run.decide(amazon, None)
                decision["decision"] = "reject"
                decision["collection_eligibility"] = "not_eligible"
                decision["evidence_mode"] = "live_network_fetch_without_supplier"
                decision["visual_evidence"] = {
                    "source_image_ref": amazon.get("image_url"),
                    "supplier_image_ref": "",
                    "contact_sheet_path": "",
                    "visual_checks": [],
                    "visual_mismatch_reasons": ["No 1688 supplier candidate was recalled for this live Amazon sample."],
                    "visual_gate_status": "reject",
                    "evidence_mode": "blocked_image_download",
                    "no_live_image_fetch": False,
                }
                decision["exact_same_product_gate"]["visual_evidence"] = decision["visual_evidence"]
                decision["reasons"] = ["No 1688 supplier candidate was recalled for this live Amazon sample."]
                decisions.append(decision)
                continue
            for supplier in suppliers[:SUPPLIER_CANDIDATE_LIMIT]:
                decisions.append(build_live_pair_decision(amazon, supplier, result=result))
        if temu:
            decision = dry_run.decide(temu, None)
            decision["visual_evidence"] = {
                "source_image_ref": temu.get("image_url"),
                "supplier_image_ref": "",
                "contact_sheet_path": "",
                "visual_checks": [],
                "visual_mismatch_reasons": ["Temu is reference_only and cannot enter collection."],
                "visual_gate_status": "reference_only",
                "evidence_mode": "live_image_url_only" if temu.get("image_url") else "blocked_image_download",
                "no_live_image_fetch": False,
            }
            decision["exact_same_product_gate"]["visual_evidence"] = decision["visual_evidence"]
            decision["evidence_mode"] = "live_reference_only"
            decisions.append(decision)
        for decision in decisions:
            if decision.get("source_platform") == "amazon":
                decision["next_action"] = "user_confirm_before_scene6_collection" if decision.get("decision") == "pass" else decision["next_action"]
    return decisions


def apply_decision_outcome_from_gates(decision: dict[str, Any]) -> dict[str, Any]:
    updated = deepcopy(decision)
    gate = updated.get("exact_same_product_gate") or {}
    visual_evidence = updated.get("visual_evidence") or {}
    pricing = updated.get("pricing")
    score = float(updated.get("score") or 0)
    score_reasons = []
    if isinstance(updated.get("score_breakdown"), dict):
        score_reasons = list(updated.get("reasons") or [])
    risk_scan = updated.get("risk_scan") or {}
    risk_flags = list(updated.get("risk_flags") or [])
    gate_passed = gate.get("gate_status") == "pass"
    visual_passed = visual_evidence.get("visual_gate_status") == "pass" or (gate.get("manual_image_review") or {}).get("status") == "pass"
    acceptance_status = (updated.get("acceptance_gate_summary") or {}).get("status")

    updated.update({"queue_eligible": False})
    if risk_scan.get("matched"):
        updated.update(
            {
                "decision": "review_to_user_confirm",
                "collection_eligibility": "needs_review",
                "reasons": ["High-risk exclusion keyword matched; product cannot auto-pass.", *score_reasons],
                "next_action": "human_risk_review",
                "operational_judgment": "人工复核",
            }
        )
    elif "negative_potential_index" in risk_flags or score < 50:
        updated.update(
            {
                "decision": "reject",
                "collection_eligibility": "not_eligible",
                "reasons": score_reasons or ["Decision score is below the listing threshold."],
                "next_action": "do_not_collect",
                "operational_judgment": "放弃",
            }
        )
    elif gate_passed and visual_passed and pricing and score >= 75 and not dry_run.pass_blocking_risk_flags(risk_flags) and acceptance_status == "pass":
        updated.update(
            {
                "decision": "pass",
                "collection_eligibility": "eligible",
                "reasons": ["Manual review, acceptance gates, pricing, and risk scan passed.", *score_reasons],
                "next_action": "dianxiaomi_safe_handoff",
                "queue_eligible": True,
                "operational_judgment": "推荐采集",
            }
        )
    elif gate_passed and visual_passed and acceptance_status != "pass":
        summary = updated.get("acceptance_gate_summary") or {}
        status = summary.get("status") or "review"
        updated.update(
            {
                "decision": "blocked" if status == "blocked" else "reject" if status == "reject" else "review_to_user_confirm",
                "collection_eligibility": "blocked" if status == "blocked" else "not_eligible" if status == "reject" else "needs_review",
                "reasons": [
                    "Active acceptance scenario did not pass after manual review replay.",
                    *list(summary.get("reasons") or []),
                    *score_reasons,
                ],
                "next_action": "collect_more_evidence" if status == "blocked" else "do_not_collect" if status == "reject" else "manual_review_before_collection",
                "operational_judgment": "阻塞" if status == "blocked" else "放弃" if status == "reject" else "人工复核",
            }
        )
    elif updated.get("listing_allowed") and pricing:
        updated.update(
            {
                "decision": "review_to_user_confirm",
                "collection_eligibility": "needs_review",
                "reasons": [
                    *list(gate.get("reasons") or []),
                    *list(visual_evidence.get("visual_mismatch_reasons") or []),
                    *score_reasons,
                ],
                "next_action": "manual_review_before_collection",
                "operational_judgment": "人工复核",
            }
        )
    else:
        updated.update(
            {
                "decision": "reject",
                "collection_eligibility": "not_eligible",
                "reasons": [*list(gate.get("reasons") or []), *score_reasons],
                "next_action": "do_not_collect",
                "operational_judgment": "放弃",
            }
        )
    return updated


def replay_manual_review_result(result: dict[str, Any]) -> dict[str, Any]:
    updated = deepcopy(result)
    updated["source_task"] = ensure_source_task_parameter_model(updated.get("source_task"))
    updated["task_intent"] = task_intent_from_runtime(updated["source_task"])
    updated["search_strategy_contract"] = search_strategy_from_intent(updated["task_intent"])
    image_verdicts = load_manual_1688_image_review_verdicts()
    compliance_verdicts = load_compliance_manual_review_verdicts()
    changes: list[dict[str, Any]] = []
    replayed_decisions: list[dict[str, Any]] = []
    for decision in updated.get("decisions") or []:
        if decision.get("source_platform") != "amazon":
            replayed_decisions.append(decision)
            continue
        before = {
            "decision": decision.get("decision"),
            "collection_eligibility": decision.get("collection_eligibility"),
            "queue_eligible": decision.get("queue_eligible"),
            "acceptance_status": (decision.get("acceptance_gate_summary") or {}).get("status"),
            "exact_gate_status": (decision.get("exact_same_product_gate") or {}).get("gate_status"),
            "compliance_status": (decision.get("compliance_review") or {}).get("status"),
        }
        source = source_by_id(updated, decision.get("source_product_id"))
        supplier = supplier_by_id(updated, decision.get("supplier_candidate_id"))
        if not source or not supplier:
            replayed_decisions.append(decision)
            continue
        replayed = deepcopy(decision)
        gate = apply_manual_1688_image_review(replayed.get("exact_same_product_gate") or {}, source, supplier, image_verdicts)
        replayed["exact_same_product_gate"] = gate
        replayed["compliance_review"] = compliance_review_status(source, compliance_verdicts)
        visual_evidence = replayed.get("visual_evidence") or {}
        if (gate.get("manual_image_review") or {}).get("status") == "pass":
            visual_evidence = {
                **visual_evidence,
                "visual_gate_status": "pass",
                "evidence_mode": "manual_image_review_verified",
                "visual_mismatch_reasons": [],
            }
            replayed["visual_evidence"] = visual_evidence
            replayed["exact_same_product_gate"]["visual_evidence"] = visual_evidence
        replayed["acceptance_gates"] = {}
        for scenario in active_acceptance_scenarios():
            scenario_gate = evaluate_acceptance_gate(
                source=source,
                supplier=supplier,
                decision={"exact_same_product_gate": gate, "pricing": replayed.get("pricing") or {}},
                scenario=scenario,
                context={
                    "temu_competition_count": supplier.get("temu_competition_count") if supplier else None,
                    "visual_ip_logo_patent_review": replayed["compliance_review"].get("status"),
                },
            )
            replayed["acceptance_gates"][scenario["scenario_id"]] = scenario_gate
        replayed["acceptance_gate_summary"] = summarize_acceptance_gates(replayed["acceptance_gates"])
        replayed = apply_decision_outcome_from_gates(replayed)
        after = {
            "decision": replayed.get("decision"),
            "collection_eligibility": replayed.get("collection_eligibility"),
            "queue_eligible": replayed.get("queue_eligible"),
            "acceptance_status": (replayed.get("acceptance_gate_summary") or {}).get("status"),
            "exact_gate_status": (replayed.get("exact_same_product_gate") or {}).get("gate_status"),
            "compliance_status": (replayed.get("compliance_review") or {}).get("status"),
        }
        if before != after:
            changes.append(
                {
                    "source_product_id": replayed.get("source_product_id"),
                    "supplier_candidate_id": replayed.get("supplier_candidate_id"),
                    "before": before,
                    "after": after,
                }
            )
        replayed_decisions.append(replayed)
    updated["decisions"] = replayed_decisions
    updated["acceptance_field_matrix"] = build_acceptance_field_matrix(replayed_decisions)
    updated["exact_same_product_gate_evidence"] = [
        {
            "source_product_id": item.get("source_product_id"),
            "supplier_candidate_id": item.get("supplier_candidate_id"),
            "gate_status": item.get("exact_same_product_gate", {}).get("gate_status"),
            "exact_match": item.get("exact_same_product_gate", {}).get("exact_match"),
            "confidence": item.get("exact_same_product_gate", {}).get("confidence"),
            "manual_image_review": item.get("exact_same_product_gate", {}).get("manual_image_review"),
            "reasons": item.get("exact_same_product_gate", {}).get("reasons", []),
        }
        for item in replayed_decisions
        if item.get("source_platform") == "amazon"
    ]
    updated["pricing_evidence"] = [
        {"source_product_id": item.get("source_product_id"), "supplier_candidate_id": item.get("supplier_candidate_id"), "pricing": item.get("pricing")}
        for item in replayed_decisions
        if item.get("source_platform") == "amazon"
    ]
    updated["risk_gate_evidence"] = [
        {"source_product_id": item.get("source_product_id"), "risk_scan": item.get("risk_scan"), "risk_flags": item.get("risk_flags", [])}
        for item in replayed_decisions
        if item.get("source_platform") == "amazon"
    ]
    updated["manual_review_replay"] = {
        "status": "applied",
        "changed_decision_count": len(changes),
        "changes": changes,
        "manual_1688_verdict_count": len(image_verdicts),
        "compliance_verdict_count": len(compliance_verdicts),
    }
    assess_dianxiaomi_handoff(updated, replayed_decisions)
    updated["manual_review_worklist"] = build_manual_review_worklist(updated, replayed_decisions)
    MANUAL_REVIEW_WORKLIST_PATH.write_text(json.dumps(updated["manual_review_worklist"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return updated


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


def build_scene6_collection_queue(result: dict[str, Any], decisions: list[dict[str, Any]]) -> dict[str, Any]:
    return build_shared_scene6_collection_queue(
        result,
        decisions,
        source_result_path=str(RESULT_PATH.relative_to(HERE)),
    )


def compact_acceptance_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for key in ("value", "margin", "days_since_listing", "gate_status", "estimated_margin", "evidence_quality"):
        if key in evidence:
            compact[key] = evidence[key]
    return compact


def build_acceptance_field_matrix(decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for decision in decisions:
        if decision.get("source_platform") != "amazon":
            continue
        for scenario_id, gate in (decision.get("acceptance_gates") or {}).items():
            for criterion_id, criterion in (gate.get("criteria") or {}).items():
                evidence = criterion.get("evidence") or {}
                rows.append(
                    {
                        "source_product_id": decision.get("source_product_id"),
                        "supplier_candidate_id": decision.get("supplier_candidate_id"),
                        "decision": decision.get("decision"),
                        "scenario_id": scenario_id,
                        "criterion_id": criterion_id,
                        "status": criterion.get("status"),
                        "reason": criterion.get("reason"),
                        "evidence": compact_acceptance_evidence(evidence),
                    }
                )
    return rows


def build_manual_review_worklist(result: dict[str, Any], decisions: list[dict[str, Any]]) -> dict[str, Any]:
    tasks: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    estimated_evidence_by_source: dict[tuple[str, str], dict[str, Any]] = {}
    for item in result.get("seller_count_enrichment") or []:
        source_id = str(item.get("source_product_id") or "")
        if source_id:
            estimated_evidence_by_source[(source_id, "seller_count_ge_2")] = item
    for item in result.get("temu_competition_enrichment") or []:
        source_id = str(item.get("source_product_id") or "")
        if source_id:
            estimated_evidence_by_source[(source_id, "temu_competition_0_2")] = item

    def add_task(action_type: str, source_id: Any, supplier_id: Any = "", **payload: Any) -> None:
        key = (action_type, str(source_id or ""), str(supplier_id or ""))
        if key in seen:
            return
        seen.add(key)
        tasks.append(
            {
                "action_type": action_type,
                "source_product_id": source_id,
                "supplier_candidate_id": supplier_id or "",
                **payload,
            }
        )

    for decision in decisions:
        if decision.get("source_platform") != "amazon":
            continue
        source_id = decision.get("source_product_id")
        supplier_id = decision.get("supplier_candidate_id")
        exact_gate = decision.get("exact_same_product_gate") or {}
        manual_image_review = exact_gate.get("manual_image_review") or {}
        if exact_gate.get("gate_status") != "pass" and manual_image_review.get("status") != "pass":
            add_task(
                "1688_image_same_product_review",
                source_id,
                supplier_id,
                status=manual_image_review.get("status") or "pending",
                evidence_path=(decision.get("visual_evidence") or {}).get("contact_sheet_path"),
                instruction="Confirm whether Amazon image and 1688 image are the same sellable product. Set verdict pass/reject in 1688_manual_image_review_verdicts.json.",
            )

        compliance = decision.get("compliance_review") or {}
        if compliance.get("status") != "pass":
            add_task(
                "compliance_logo_patent_eu_review",
                source_id,
                "",
                status=compliance.get("status") or "pending",
                evidence_path=compliance.get("evidence_path") or (decision.get("visual_evidence") or {}).get("contact_sheet_path"),
                reason=compliance.get("reason"),
                instruction="Review brand/logo, patent/design, EU qualification, and restricted category fields in compliance_manual_review_verdicts.json.",
            )

    for row in result.get("acceptance_field_matrix") or []:
        if row.get("status") != "review":
            continue
        criterion = row.get("criterion_id")
        evidence = row.get("evidence") or {}
        if evidence.get("evidence_quality") == "estimated" or criterion in {"seller_count_ge_2", "temu_competition_0_2"}:
            source_id = row.get("source_product_id")
            estimation_evidence = estimated_evidence_by_source.get((str(source_id or ""), str(criterion or ""))) or {}
            add_task(
                "estimated_field_manual_verification",
                source_id,
                row.get("supplier_candidate_id"),
                status="review",
                criterion_id=criterion,
                evidence=evidence,
                estimation_evidence={
                    key: estimation_evidence.get(key)
                    for key in (
                        "query",
                        "status",
                        "candidate_count",
                        "same_product_candidate_count",
                        "same_product_seller_count_estimated",
                        "temu_competition_count_estimated",
                        "identity_basis",
                        "same_product_previews",
                        "manual_review_guidance",
                    )
                    if key in estimation_evidence
                },
                reason=row.get("reason"),
                instruction="Estimated evidence must be manually confirmed or rerun when Sorftime returns strict fields.",
            )

    if result.get("dianxiaomi_handoff", {}).get("status") == "waiting_user_confirmation":
        add_task(
            "dianxiaomi_user_confirmation",
            "task",
            "",
            status="waiting_user_confirmation",
            evidence_path=result.get("dianxiaomi_handoff", {}).get("collection_queue_path"),
            instruction="User must confirm selected_rows before any Scene6/Dianxiaomi collection execution.",
        )

    counts = dict(sorted({item["action_type"]: 0 for item in tasks}.items()))
    for item in tasks:
        counts[item["action_type"]] = counts.get(item["action_type"], 0) + 1
    return {
        "schema_version": "koko_running.v1_0_0.manual_review_worklist.v1",
        "generated_at": now_iso(),
        "source_result_path": str(RESULT_PATH.relative_to(HERE)),
        "task_count": len(tasks),
        "action_type_counts": counts,
        "tasks": tasks,
    }


def run_scene6_preconfirm(queue_path: Path) -> dict[str, Any]:
    command = [
        sys.executable,
        str(KOKO_SCENE6_WRAPPER),
        "--collection-queue",
        str(queue_path),
        "--out",
        str(SCENE6_PRECONFIRM_RESULT_PATH),
        "--report",
        str(SCENE6_PRECONFIRM_REPORT_PATH),
    ]
    evidence: dict[str, Any] = {
        "entrypoint_found": KOKO_SCENE6_WRAPPER.exists(),
        "entrypoint_path": str(KOKO_SCENE6_WRAPPER),
        "command": [sys.executable, str(KOKO_SCENE6_WRAPPER), "--collection-queue", str(queue_path), "--out", str(SCENE6_PRECONFIRM_RESULT_PATH), "--report", str(SCENE6_PRECONFIRM_REPORT_PATH)],
        "exit_code": None,
        "stdout": "",
        "stderr": "",
        "result_status": "",
        "blocked_reason": "",
        "result_path": str(SCENE6_PRECONFIRM_RESULT_PATH.relative_to(HERE)),
        "report_path": str(SCENE6_PRECONFIRM_REPORT_PATH.relative_to(HERE)),
    }
    if not KOKO_SCENE6_WRAPPER.exists():
        evidence["blocked_reason"] = "Scene6WrapperMissing"
        return evidence
    completed = subprocess.run(command, cwd=str(HERE), text=True, capture_output=True, timeout=120, check=False)
    evidence["exit_code"] = completed.returncode
    evidence["stdout"] = str(sanitize_scalar(completed.stdout.strip()))
    evidence["stderr"] = str(sanitize_scalar(completed.stderr.strip()))
    if SCENE6_PRECONFIRM_RESULT_PATH.exists():
        try:
            preconfirm = json.loads(SCENE6_PRECONFIRM_RESULT_PATH.read_text(encoding="utf-8"))
            evidence["result_status"] = str(preconfirm.get("status") or "")
            evidence["blocked_reason"] = str(preconfirm.get("blocked_reason") or (preconfirm.get("diagnostics") or {}).get("blocker") or "")
            evidence["result_preview"] = safe_preview(preconfirm)
        except json.JSONDecodeError:
            evidence["blocked_reason"] = "PreconfirmResultInvalidJson"
    return evidence


def write_blocked_dianxiaomi_handoff_payload(reason: str, collection_queue_path: str = "") -> str:
    payload = {
        "schema_version": "koko_running.v1_0_0.dianxiaomi_handoff_payload.v1",
        "generated_at": now_iso(),
        "status": "blocked",
        "reason": reason,
        "publish_allowed": False,
        "allowed_target_actions": [],
        "live_collection_attempted": False,
        "collection_queue_path": collection_queue_path,
        "candidates": [],
    }
    DIANXIAOMI_HANDOFF_PAYLOAD_PATH.parent.mkdir(parents=True, exist_ok=True)
    DIANXIAOMI_HANDOFF_PAYLOAD_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(DIANXIAOMI_HANDOFF_PAYLOAD_PATH.relative_to(HERE))


def assess_dianxiaomi_handoff(result: dict[str, Any], decisions: list[dict[str, Any]]) -> None:
    pass_decisions = pass_decisions_for_collection(decisions)
    review_decisions = review_decisions_for_collection(decisions)
    handoff = result.setdefault("dianxiaomi_handoff", {})
    handoff.setdefault("redacted_evidence", {})
    result.setdefault("blockers", [])
    result.setdefault("user_action_required", [])
    preflight = result.get("preflight") if isinstance(result.get("preflight"), dict) else {}
    dotenv_keys = preflight.get("dotenv_related_key_names") if isinstance(preflight.get("dotenv_related_key_names"), dict) else {}
    adspower_keys = dotenv_keys.get(".env.local", [])
    handoff["redacted_evidence"]["adspower_key_names_present"] = adspower_keys
    handoff["redacted_evidence"]["dianxiaomi_safe_api_or_queue_entry"] = str(KOKO_SCENE6_WRAPPER)
    handoff["redacted_evidence"]["safe_live_entry_found"] = KOKO_SCENE6_WRAPPER.exists()
    handoff["redacted_evidence"]["entrypoint_found"] = KOKO_SCENE6_WRAPPER.exists()
    handoff["redacted_evidence"]["entrypoint_path"] = str(KOKO_SCENE6_WRAPPER)
    queue = build_scene6_collection_queue(result, decisions)
    handoff_plan = collection_handoff_plan(decisions, queue)
    if decisions:
        SCENE6_COLLECTION_QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SCENE6_COLLECTION_QUEUE_PATH.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if handoff_plan["status"] == "waiting_user_confirmation":
        preconfirm_evidence = run_scene6_preconfirm(SCENE6_COLLECTION_QUEUE_PATH)
        selected_decision_ids = {str(row.get("decision_id") or "") for row in queue["selected_rows"]}
        handoff_candidates = [item for item in pass_decisions if str(item.get("decision_id") or "") in selected_decision_ids]
        payload = {
            "schema_version": "koko_running.v1_0_0.dianxiaomi_handoff_payload.v1",
            "generated_at": now_iso(),
            "status": "waiting_user_confirmation",
            "publish_allowed": False,
            "allowed_target_actions": ["draft", "collection_queue", "import_queue"],
            "live_collection_attempted": False,
            "collection_queue_path": str(SCENE6_COLLECTION_QUEUE_PATH.relative_to(HERE)),
            "preconfirm_result_path": str(SCENE6_PRECONFIRM_RESULT_PATH.relative_to(HERE)),
            "candidates": [
                {
                    "decision_id": item.get("decision_id"),
                    "decision": item.get("decision"),
                    "source": {
                        "platform": item.get("source_platform"),
                        "source_product_id": item.get("source_product_id"),
                    },
                    "supplier_candidate_id": item.get("supplier_candidate_id"),
                    "pricing": item.get("pricing"),
                    "risk": {
                        "risk_flags": item.get("risk_flags", []),
                        "risk_scan": item.get("risk_scan"),
                    },
                    "report": {
                        "result_path": str(RESULT_PATH.relative_to(HERE)),
                        "report_path": str(REPORT_PATH.relative_to(HERE)),
                        "visual_evidence": item.get("visual_evidence"),
                    },
                }
                for item in handoff_candidates[:3]
            ],
        }
        DIANXIAOMI_HANDOFF_PAYLOAD_PATH.parent.mkdir(parents=True, exist_ok=True)
        DIANXIAOMI_HANDOFF_PAYLOAD_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        handoff.update(
            {
                "attempted": True,
                "status": "waiting_user_confirmation",
                "result_id_or_blocker": preconfirm_evidence.get("blocked_reason") or "UserConfirmationRequired",
                "handoff_payload_created": True,
                "handoff_payload_path": str(DIANXIAOMI_HANDOFF_PAYLOAD_PATH.relative_to(HERE)),
                "collection_queue_path": str(SCENE6_COLLECTION_QUEUE_PATH.relative_to(HERE)),
                "preconfirm_result_path": str(SCENE6_PRECONFIRM_RESULT_PATH.relative_to(HERE)),
                "preconfirm_report_path": str(SCENE6_PRECONFIRM_REPORT_PATH.relative_to(HERE)),
                "live_collection_attempted": False,
                "publish_attempted": False,
            }
        )
        handoff["redacted_evidence"]["preconfirm"] = preconfirm_evidence
        handoff["redacted_evidence"]["selected_count"] = queue["selected_count"]
        handoff["redacted_evidence"]["discarded_count"] = queue["discarded_count"]
        result["live_collection_attempted"] = False
        result["live_collection_result"] = "waiting_user_confirmation"
        result["blockers"].append(
            "UserConfirmationRequired: Koko Scene6 店小秘采集入口已内化到 Koko package；真实店小秘采集需要老方确认后才执行。"
        )
        result["user_action_required"].append(
            "老方确认 selected_rows 后，Shirley 才能单独触发 Koko Scene6 wrapper with --user-confirmed；本轮未采集、未发布。"
        )
        return
    if handoff_plan["reason"] == "pass_product_failed_collection_queue_gate":
        queue_path = str(SCENE6_COLLECTION_QUEUE_PATH.relative_to(HERE)) if decisions else ""
        blocked_payload_path = write_blocked_dianxiaomi_handoff_payload("pass_product_failed_collection_queue_gate", queue_path)
        handoff.update(
            {
                "attempted": False,
                "status": "blocked",
                "result_id_or_blocker": "pass_product_failed_collection_queue_gate",
                "handoff_payload_created": False,
                "handoff_payload_path": blocked_payload_path,
                "collection_queue_path": queue_path,
                "live_collection_attempted": False,
                "publish_attempted": False,
            }
        )
        handoff["redacted_evidence"]["selected_count"] = queue["selected_count"]
        handoff["redacted_evidence"]["discarded_count"] = queue["discarded_count"]
        result["live_collection_attempted"] = False
        result["live_collection_result"] = "blocked"
        result["blockers"].append(
            "pass_product_failed_collection_queue_gate: 存在 pass 决策，但缺少可入队字段，例如有效 1688 product_url 或 queue_eligible。"
        )
        result["user_action_required"].append(
            "补齐 pass 商品的 1688 product_url、listing_allowed、collection_eligibility 和 queue_eligible 后再生成店小秘队列。"
        )
        return
    if handoff_plan["reason"] == "manual_review_required_no_pass_for_dianxiaomi_collection":
        queue_path = str(SCENE6_COLLECTION_QUEUE_PATH.relative_to(HERE)) if decisions else ""
        blocked_payload_path = write_blocked_dianxiaomi_handoff_payload("manual_review_required_no_pass_for_dianxiaomi_collection", queue_path)
        handoff.update(
            {
                "attempted": False,
                "status": "blocked",
                "result_id_or_blocker": "manual_review_required_no_pass_for_dianxiaomi_collection",
                "handoff_payload_created": False,
                "handoff_payload_path": blocked_payload_path,
                "collection_queue_path": queue_path,
                "live_collection_attempted": False,
                "publish_attempted": False,
            }
        )
        handoff["redacted_evidence"]["selected_count"] = queue["selected_count"]
        handoff["redacted_evidence"]["discarded_count"] = queue["discarded_count"]
        result["live_collection_attempted"] = False
        result["live_collection_result"] = "blocked"
        result["blockers"].append(
            "manual_review_required_no_pass_for_dianxiaomi_collection: review 商品不能进入店小秘采集队列，必须先完成同款、合规、估算字段或利润人工复核。"
        )
        result["user_action_required"].append(
            "先完成 manual_review_worklist 中的复核项；只有复核后变为 pass 且 collection_eligibility=eligible 的 Amazon 商品才能进入店小秘队列。"
        )
        return
    if handoff_plan["reason"] == "no_pass_product_for_live_collection_attempt":
        queue_path = str(SCENE6_COLLECTION_QUEUE_PATH.relative_to(HERE)) if decisions else ""
        blocked_payload_path = write_blocked_dianxiaomi_handoff_payload("no_pass_product_for_live_collection_attempt", queue_path)
        handoff.update(
            {
                "attempted": False,
                "status": "blocked",
                "result_id_or_blocker": "no_pass_product_for_live_collection_attempt",
                "handoff_payload_created": False,
                "handoff_payload_path": blocked_payload_path,
                "collection_queue_path": queue_path,
            }
        )
        result["live_collection_attempted"] = False
        result["live_collection_result"] = "blocked"
        if decisions:
            result["blockers"].append(
                "live_sample_limit_reached_no_pass: live Amazon + 1688 evidence produced decisions, but no Amazon product passed or reached user-confirm handoff."
            )
            result["user_action_required"].append(
                "Review the live rejected/review decision evidence, then choose whether to rerun with another sample/category or manually override outside this safe executor."
            )
        return


def finalize_result(
    result: dict[str, Any],
    amazon_samples: list[dict[str, Any]],
    temu: dict[str, Any] | None,
    suppliers: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
) -> dict[str, Any]:
    result["sources"] = [*amazon_samples, *([temu] if temu else [])]
    result["supplier_candidates"] = suppliers
    result["decisions"] = decisions
    result["exact_same_product_gate_evidence"] = [
        {
            "source_product_id": item["source_product_id"],
            "supplier_candidate_id": item.get("supplier_candidate_id"),
            "gate_status": item.get("exact_same_product_gate", {}).get("gate_status"),
            "exact_match": item.get("exact_same_product_gate", {}).get("exact_match"),
            "confidence": item.get("exact_same_product_gate", {}).get("confidence"),
            "reasons": item.get("exact_same_product_gate", {}).get("reasons", []),
            "visual_evidence": item.get("visual_evidence"),
        }
        for item in decisions
    ]
    result["pricing_evidence"] = [
        {
            "source_product_id": item["source_product_id"],
            "supplier_candidate_id": item.get("supplier_candidate_id"),
            "pricing": item.get("pricing"),
        }
        for item in decisions
        if item.get("pricing")
    ]
    result["risk_gate_evidence"] = [
        {
            "source_product_id": item["source_product_id"],
            "risk_scan": item.get("risk_scan"),
            "risk_flags": item.get("risk_flags", []),
        }
        for item in decisions
    ]
    result["acceptance_field_matrix"] = build_acceptance_field_matrix(decisions)
    task_requirements = task_level_requirements_from_scenario()
    result["task_level_acceptance"] = {
        "diverse_category_requirement": {
            **task_requirements,
            **evaluate_task_level_acceptance(
                amazon_samples,
                required_product_count=task_requirements["required_product_count"],
                required_distinct_categories=task_requirements["required_distinct_categories"],
                reject_duplicate_categories=task_requirements["reject_duplicate_categories"],
            ),
        }
    }
    runtime_budget_blocked = "max_runtime_seconds_exceeded" in result["blockers"]
    if not runtime_budget_blocked:
        assess_dianxiaomi_handoff(result, decisions)
    if result["sorftime_amazon_call"]["status"] != "passed":
        result["blockers"].append("sorftime_amazon_live_call_blocked")
        result["user_action_required"].append("Restore Sorftime Amazon MCP access and rerun the live value-loop.")
    if result["temu_call"]["status"] != "passed":
        result["blockers"].append("temu_live_reference_call_blocked")
    if result["supplier_recall_call"]["status"] != "passed":
        result["blockers"].append("supplier_1688_live_recall_blocked")
        if result["supplier_recall_call"].get("status") == "blocked":
            result["user_action_required"].append("1688 recall was blocked or unavailable; clear verification control manually or provide a safe 1688 API/MCP entry.")
    amazon_decisions = [item for item in decisions if item.get("source_platform") == "amazon"]
    if amazon_samples and len(amazon_samples) >= result["sample_limit"] and amazon_decisions and not any(item.get("decision") == "pass" for item in amazon_decisions):
        if "live_sample_limit_reached_no_pass" not in result["blockers"]:
            result["blockers"].append("live_sample_limit_reached_no_pass")
    result["manual_review_worklist"] = build_manual_review_worklist(result, decisions)
    MANUAL_REVIEW_WORKLIST_PATH.write_text(
        json.dumps(result["manual_review_worklist"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    reached_live_decision = bool(amazon_samples and suppliers and decisions)
    if runtime_budget_blocked:
        result["status"] = "blocked"
        result["live_collection_result"] = "blocked"
    elif reached_live_decision and not result["blockers"] and result["live_collection_result"] in {"queued", "draft_created"}:
        result["status"] = "pass"
    elif reached_live_decision:
        result["status"] = "partial"
    else:
        result["status"] = "blocked"
    result["live_business_actions_executed"] = result["live_collection_result"] in {"queued", "draft_created"}
    result["secret_values_printed"] = False
    return result



def render_report(result: dict[str, Any]) -> str:
    return report_service.render_report(result)


def decision_bucket(decision: dict[str, Any]) -> str:
    return report_service.decision_bucket(decision)


def compact_money(value: Any, currency: str = "") -> str:
    return report_service.compact_money(value, currency)


def render_operational_decision_report(result: dict[str, Any]) -> str:
    return report_service.render_operational_decision_report(result)


def render_operational_decision_item(result: dict[str, Any], decision: dict[str, Any]) -> list[str]:
    return report_service.render_operational_decision_item(result, decision)


def live_index(result: dict[str, Any]) -> dict[str, Any]:
    return report_service.live_index(
        result,
        manual_review_worklist_path=str(MANUAL_REVIEW_WORKLIST_PATH.relative_to(HERE)),
    )


def render_live_package_md(result: dict[str, Any], filename: str) -> str:
    return report_service.render_live_package_md(result, filename)


def write_outputs(result: dict[str, Any]) -> None:
    report_service.write_outputs(
        result,
        here=HERE,
        out_dir=OUT_DIR,
        result_path=RESULT_PATH,
        report_path=REPORT_PATH,
        operational_report_path=OPERATIONAL_REPORT_PATH,
        task_intent_path=TASK_INTENT_PATH,
        search_strategy_path=SEARCH_STRATEGY_PATH,
        manual_review_worklist_path=MANUAL_REVIEW_WORKLIST_PATH,
        live_package_dir=LIVE_PACKAGE_DIR,
    )




def parse_runtime_args(argv: list[str] | None = None) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description="Run Koko live value-loop in optimized mode.")
    parser.add_argument("--amazon-sample-limit", type=int, default=AMAZON_SAMPLE_LIMIT)
    parser.add_argument("--amazon-pages", default=",".join(str(page) for page in AMAZON_PAGE_RANGE))
    parser.add_argument("--amazon-keywords", default="")
    parser.add_argument("--task-model-id", default="")
    parser.add_argument("--task-model", default="")
    parser.add_argument("--task-category", default="")
    parser.add_argument("--task-exclusions", default="")
    parser.add_argument("--task-target-count", type=int, default=None)
    parser.add_argument("--custom-params-json", default="")
    parser.add_argument(
        "--acceptance-scenario",
        action="append",
        default=[],
        help="Acceptance scenario JSON path or filename under acceptance_scenarios/. Can be repeated.",
    )
    parser.add_argument("--supplier-candidate-limit", type=int, default=SUPPLIER_CANDIDATE_LIMIT)
    parser.add_argument("--supplier-timeout", type=float, default=DEFAULT_SUPPLIER_TIMEOUT_SECONDS)
    parser.add_argument("--supplier-workers", type=int, default=DEFAULT_SUPPLIER_WORKERS)
    parser.add_argument("--image-fetch-timeout", type=float, default=25)
    parser.add_argument("--max-runtime-seconds", type=int, default=120)
    parser.add_argument("--skip-visual-evidence", action="store_true")
    parser.add_argument("--replay-manual-review-only", action="store_true")
    parser.add_argument("--replay-result-path", default=str(RESULT_PATH))
    parser.add_argument("--prefilter-child-sales-min", type=float, default=None)
    parser.add_argument("--prefilter-child-sales-max", type=float, default=None)
    parser.add_argument("--prefilter-aggregate-sales-max", type=float, default=None)
    parser.add_argument("--prefilter-aggregate-sales-multiplier", type=float, default=4.0)
    parser.add_argument("--prefilter-listing-age-max-days", type=float, default=None)
    parser.add_argument("--prefilter-variant-count-max", type=float, default=None)
    parser.add_argument(
        "--speed",
        choices=("normal", "fast"),
        default="normal",
        help="normal: current workflow; fast: enable safe speed presets",
    )
    args = parser.parse_args(argv)

    try:
        amazon_pages = [int(item.strip()) for item in str(args.amazon_pages).replace(" ", "").split(",") if item.strip()]
        if not amazon_pages:
            raise ValueError
    except ValueError:
        parser.error("--amazon-pages must be comma-separated integers, e.g. 1,2,3")

    acceptance_scenario_paths: list[str] = []
    for raw in args.acceptance_scenario:
        for item in str(raw).split(","):
            item = item.strip()
            if item:
                scenario_path = resolve_acceptance_scenario_path(item)
                if not scenario_path.exists():
                    parser.error(f"--acceptance-scenario does not exist: {item}")
                acceptance_scenario_paths.append(str(scenario_path))
    custom_params: dict[str, Any] = {}
    if str(args.custom_params_json).strip():
        raw_custom = str(args.custom_params_json).strip()
        custom_path = Path(raw_custom)
        try:
            if custom_path.exists():
                custom_params = json.loads(custom_path.read_text(encoding="utf-8"))
            else:
                custom_params = json.loads(raw_custom)
        except json.JSONDecodeError as exc:
            parser.error(f"--custom-params-json must be valid JSON or a JSON file path: {exc}")
        if not isinstance(custom_params, dict):
            parser.error("--custom-params-json must decode to a JSON object")

    config = {
        "amazon_sample_limit": max(1, int(args.amazon_sample_limit)),
        "amazon_pages": amazon_pages,
        "amazon_keywords": [item.strip() for item in str(args.amazon_keywords).split(",") if item.strip()],
        "task_model_id": args.task_model_id.strip() or None,
        "task_model": args.task_model.strip() or None,
        "task_category": args.task_category.strip() or None,
        "task_exclusions": [item.strip() for item in str(args.task_exclusions).split(",") if item.strip()] or None,
        "task_target_count": args.task_target_count,
        "custom_params": custom_params,
        "acceptance_scenario_paths": acceptance_scenario_paths,
        "supplier_candidate_limit": max(1, int(args.supplier_candidate_limit)),
        "supplier_timeout": max(1.0, float(args.supplier_timeout)),
        "supplier_workers": max(1, int(args.supplier_workers)),
        "image_fetch_timeout": max(1.0, float(args.image_fetch_timeout)),
        "max_runtime_seconds": max(1, int(args.max_runtime_seconds)),
        "skip_visual_evidence": bool(args.skip_visual_evidence),
        "replay_manual_review_only": bool(args.replay_manual_review_only),
        "replay_result_path": args.replay_result_path,
        "speed": args.speed,
        "prefilter_child_sales_min": args.prefilter_child_sales_min,
        "prefilter_child_sales_max": args.prefilter_child_sales_max,
        "prefilter_aggregate_sales_max": args.prefilter_aggregate_sales_max,
        "prefilter_aggregate_sales_multiplier": max(0.0, float(args.prefilter_aggregate_sales_multiplier)),
        "prefilter_listing_age_max_days": args.prefilter_listing_age_max_days,
        "prefilter_variant_count_max": args.prefilter_variant_count_max,
    }

    if args.speed == "fast":
        config.update(
            {
                "supplier_workers": min(config["supplier_workers"], MAX_SUPPLIER_WORKERS),
                "supplier_timeout": min(config["supplier_timeout"], 30.0),
                "image_fetch_timeout": min(config["image_fetch_timeout"], 15.0),
            }
        )

    return config


def run_live_value_loop() -> dict[str, Any]:
    config = _runtime_config()
    sample_limit = int(config.get("amazon_sample_limit", AMAZON_SAMPLE_LIMIT))
    supplier_limit = int(config.get("supplier_candidate_limit", SUPPLIER_CANDIDATE_LIMIT))
    result = default_result(
        sample_limit=sample_limit,
        supplier_limit=supplier_limit,
        runtime_config=config,
    )
    tool_names = discover_sorftime_tools()
    amazon_samples: list[dict[str, Any]] = []
    temu: dict[str, Any] | None = None
    if not tool_names:
        result["blockers"].append("sorftime_mcp_discovery_missing_or_not_connected")
    try:
        server_name, server, server_cfg = connect_sorftime()
        if _runtime_budget_exceeded_at_phase_start(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
        if "product_search" in tool_names:
            amazon_samples = run_sorftime_amazon_samples(
                result,
                server,
                server_cfg,
                "product_search",
            )
        elif "potential_product" in tool_names:
            amazon_samples = run_sorftime_amazon_samples(
                result,
                server,
                server_cfg,
                "potential_product",
            )
        else:
            result["sorftime_amazon_call"]["blocker"] = "missing_amazon_sorftime_tool"
        if _runtime_budget_exceeded_at_phase_start(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
        if amazon_samples and "product_variations" in tool_names:
            enrich_variant_counts(result, server, server_cfg, amazon_samples)
        elif amazon_samples:
            result["variant_count_enrichment_call"].update({"attempted": False, "status": "blocked", "blocker": "missing_product_variations_tool"})
        if _runtime_budget_exceeded_at_phase_start(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
        if amazon_samples and "product_search" in tool_names:
            enrich_same_product_seller_counts(result, server, server_cfg, "product_search", amazon_samples)
        if _runtime_budget_exceeded_at_phase_start(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
        if amazon_samples and "temu_product_search_from_name" in tool_names:
            enrich_temu_competition_counts(result, server, server_cfg, "temu_product_search_from_name", amazon_samples)
        elif amazon_samples and "temu_product_search" in tool_names:
            enrich_temu_competition_counts(result, server, server_cfg, "temu_product_search", amazon_samples)
        elif amazon_samples:
            result["temu_competition_enrichment_call"].update({"attempted": False, "status": "blocked", "blocker": "missing_temu_sorftime_tool"})
        if _runtime_budget_exceeded_at_phase_start(result):
            raise RuntimeBudgetExceeded("max_runtime_seconds_exceeded")
        if "temu_product_search_from_name" in tool_names:
            temu = run_sorftime_product_call(
                result,
                "temu_call",
                server,
                server_cfg,
                "temu_product_search_from_name",
                {"name": "running waist belt", "page": 1, "site": "US"},
                normalize_temu_live,
            )
        elif "temu_product_search" in tool_names:
            temu = run_sorftime_product_call(
                result,
                "temu_call",
                server,
                server_cfg,
                "temu_product_search",
                {"productId": "running waist belt", "page": 1, "site": "US"},
                normalize_temu_live,
            )
        else:
            result["temu_call"]["blocker"] = "missing_temu_sorftime_tool"
        _ = server_name
    except RuntimeBudgetExceeded:
        _block_for_runtime_budget(result)
    except Exception as exc:
        warning = sanitize_scalar(str(exc))
        result["sorftime_amazon_call"].update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [warning]})
        result["temu_call"].update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [warning]})
    suppliers_by_source: dict[str, list[dict[str, Any]]] = {}
    if not _runtime_budget_exceeded_at_phase_start(result):
        try:
            suppliers_by_source = run_1688_live_recall_for_samples(result, amazon_samples)
        except RuntimeBudgetExceeded:
            _block_for_runtime_budget(result)
    suppliers = [supplier for items in suppliers_by_source.values() for supplier in items]
    decisions: list[dict[str, Any]] = []
    if not _runtime_budget_exceeded_at_phase_start(result):
        try:
            decisions = build_decisions(amazon_samples, temu, suppliers_by_source, result=result)
        except RuntimeBudgetExceeded:
            _block_for_runtime_budget(result)
    return finalize_result(result, amazon_samples, temu, suppliers, decisions)


def main() -> int:
    config = parse_runtime_args()
    set_runtime_config(config)
    if config.get("replay_manual_review_only"):
        replay_path = Path(str(config.get("replay_result_path") or RESULT_PATH))
        result = replay_manual_review_result(json.loads(replay_path.read_text(encoding="utf-8")))
    else:
        result = run_live_value_loop()
    write_outputs(result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "mode": result["mode"],
                "dry_run": result["dry_run"],
                "live_network_called": result["live_network_called"],
                "live_collection_result": result["live_collection_result"],
                "amazon_sample_count": result.get("amazon_sample_count"),
                "sample_limit": result.get("sample_limit"),
                "dianxiaomi_handoff": result.get("dianxiaomi_handoff", {}).get("status"),
                "result": str(RESULT_PATH),
                "report": str(REPORT_PATH),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
