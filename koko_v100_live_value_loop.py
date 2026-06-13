#!/usr/bin/env python3
"""Koko Running v1.0.0 live value-loop executor."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid
from copy import deepcopy
from datetime import datetime, timezone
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
LIVE_IMAGE_DIR = OUT_DIR / "live_images"
LIVE_CONTACT_SHEET_DIR = OUT_DIR / "live_contact_sheets"
DIANXIAOMI_HANDOFF_PAYLOAD_PATH = OUT_DIR / "dianxiaomi_handoff_payload.json"
KOKO_SCENE6_WRAPPER = HERE / "scripts" / "koko_scene6_dianxiaomi_live.py"
SCENE6_COLLECTION_QUEUE_PATH = OUT_DIR / "koko_scene6_collection_queue.json"
SCENE6_PRECONFIRM_RESULT_PATH = OUT_DIR / "koko_scene6_preconfirm_result.json"
SCENE6_PRECONFIRM_REPORT_PATH = OUT_DIR / "koko_scene6_preconfirm_report.md"
LIVE_PACKAGE_DIR = HERE / "user-live-delivery-package"
DISCOVERY_PATH = P0_DIR / "sorftime_mcp_discovery.json"
ALI1688_MODULE_PATH = P0_DIR / "ali1688_image_search_mcp_server.py"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(P0_DIR) not in sys.path:
    sys.path.insert(0, str(P0_DIR))

from koko_field_mapping_adapter import normalize_1688_supplier_candidate, normalize_amazon_source, normalize_temu_reference  # noqa: E402
import koko_v100_live_schema_probe as schema_probe  # noqa: E402
import koko_v100_value_loop_dry_run as dry_run  # noqa: E402
from ali1688_image_search_mcp_server import search_1688_by_image_impl  # noqa: E402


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

SOURCE_TASK = {
    "model": "高增长模型",
    "category": "运动跑步腰包 / running waist belt",
    "exclusions": ["带电", "液体", "易碎", "儿童/母婴", "医疗健康", "强认证敏感词"],
    "target_count": 1,
}
AMAZON_KEYWORD_FALLBACKS = ("running waist belt", "running belt", "fitness waist pack")
AMAZON_PAGE_RANGE = range(1, 4)
AMAZON_SAMPLE_LIMIT = 5
SUPPLIER_CANDIDATE_LIMIT = 3
PRODUCT_EXTRACT_LIMIT = 80


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def default_result() -> dict[str, Any]:
    run_id = f"koko-live-value-loop-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
    return {
        "schema_version": "koko_running.v1_0_0.live_value_loop_result.v1",
        "run_id": run_id,
        "generated_at": now_iso(),
        "mode": "live",
        "dry_run": False,
        "live_network_called": False,
        "live_business_actions_executed": False,
        "live_collection_attempted": False,
        "live_collection_result": "not_attempted",
        "status": "blocked",
        "source_task": SOURCE_TASK,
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
        "supplier_recall_call": call_record("local://koko_1688_image_search.search_1688_by_image"),
        "amazon_sample_count": 0,
        "amazon_attempts": [],
        "sample_limit": AMAZON_SAMPLE_LIMIT,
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


def infer_identity_fingerprint(product: dict[str, Any]) -> dict[str, Any]:
    title = str(product.get("title") or "").lower()
    product_type = "running waist belt" if "belt" in title else "running accessory"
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
    title = str(supplier.get("title") or "").lower()
    product_type = "running waist belt" if any(term in title for term in ("腰包", "belt", "跑步")) else "1688 recalled accessory"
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


def run_sorftime_amazon_samples(
    result: dict[str, Any],
    server: Any,
    server_cfg: dict[str, Any],
    tool_name: str,
) -> list[dict[str, Any]]:
    record = result["sorftime_amazon_call"]
    record.update({"attempted": True, "status": "blocked", "tool": f"mcp://sorftime/{tool_name}"})
    samples: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for keyword in AMAZON_KEYWORD_FALLBACKS:
        for page in AMAZON_PAGE_RANGE:
            if len(samples) >= AMAZON_SAMPLE_LIMIT:
                break
            attempt = {"keyword": keyword, "page": page, "status": "blocked", "extracted_count": 0, "accepted_count": 0, "blocker": ""}
            result["amazon_attempts"].append(attempt)
            record["call_count"] += 1
            result["live_network_called"] = True
            try:
                parsed = call_sorftime(server, tool_name, sorftime_amazon_payload(tool_name, keyword, page), float(server_cfg.get("timeout") or 120))
                products = extract_product_dicts(parsed)
                attempt["extracted_count"] = len(products)
                if products and not record["redacted_shape"]:
                    record["redacted_shape"] = summarize_shape(products[: min(len(products), 3)], 1)
                for raw in products:
                    if len(samples) >= AMAZON_SAMPLE_LIMIT:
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
                    samples.append(normalized)
                    attempt["accepted_count"] += 1
                attempt["status"] = "passed" if attempt["accepted_count"] else "no_new_samples"
            except Exception as exc:
                attempt.update({"status": "blocked", "blocker": type(exc).__name__})
                record["warnings"].append(sanitize_scalar(str(exc)))
                continue
        if len(samples) >= AMAZON_SAMPLE_LIMIT:
            break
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


def run_1688_live_recall_for_samples(result: dict[str, Any], amazon_samples: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    record = result["supplier_recall_call"]
    record["attempted"] = True
    per_source: dict[str, list[dict[str, Any]]] = {}
    total_candidates = 0
    for amazon in amazon_samples:
        sample_id = str(amazon.get("source_product_id") or "")
        evidence = {
            "source_product_id": sample_id,
            "source_title": amazon.get("title"),
            "source_image_url": amazon.get("image_url"),
            "supplier_candidate_count": 0,
            "decision": "blocked",
            "blocker": "",
        }
        result["per_sample_evidence"].append(evidence)
        record["call_count"] += 1
        if not amazon.get("image_url"):
            evidence["blocker"] = "missing_amazon_image_for_1688_image_search"
            record["warnings"].append(f"{sample_id}:missing_amazon_image_for_1688_image_search")
            continue
        result["live_network_called"] = True
        try:
            response = search_1688_by_image_impl(
                image_url=str(amazon["image_url"]),
                max_candidates=SUPPLIER_CANDIDATE_LIMIT,
                timeout_seconds=45,
                mode="api",
            )
        except Exception as exc:
            response = {"status": "error", "candidates": [], "blocker": type(exc).__name__, "warnings": [sanitize_scalar(str(exc))]}
        candidates = response.get("candidates") or []
        if candidates and not record["redacted_shape"]:
            record["redacted_shape"] = summarize_shape(candidates[0], 1)
        normalized: list[dict[str, Any]] = []
        for candidate in candidates[:SUPPLIER_CANDIDATE_LIMIT]:
            try:
                supplier = normalize_1688_supplier_candidate(candidate)
                supplier["offer_id"] = supplier["supplier_candidate_id"]
                supplier["source_product_id"] = sample_id
                supplier["identity_fingerprint"] = infer_supplier_identity(supplier)
                normalized.append(supplier)
            except Exception as exc:
                record["warnings"].append(f"{sample_id}:candidate_normalization_skipped:{type(exc).__name__}")
        evidence["supplier_candidate_count"] = len(normalized)
        if response.get("status") == "completed" and normalized:
            evidence["decision"] = "recalled"
        else:
            evidence["decision"] = str(response.get("status") or "blocked")
            evidence["blocker"] = sanitize_scalar(response.get("blocker") or "no_supplier_candidates")
        if response.get("warnings"):
            record["warnings"].extend(str(sanitize_scalar(item)) for item in response.get("warnings") or [])
        per_source[sample_id] = normalized
        total_candidates += len(normalized)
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
    LIVE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(25)) as client:
            resp = client.get(url, headers={"user-agent": "Mozilla/5.0 KokoLiveEvidence/1.0"})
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
            path = LIVE_IMAGE_DIR / f"{safe_file_stem(role, identity)}{ext}"
            path.write_bytes(resp.content)
            evidence.update(
                {
                    "download_status": "downloaded",
                    "local_path": str(path.relative_to(HERE)),
                    "content_type": content_type,
                    "bytes": len(resp.content),
                }
            )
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


def build_live_pair_decision(source: dict[str, Any], supplier: dict[str, Any]) -> dict[str, Any]:
    normalized = dry_run.apply_listing_policy(source)
    score = dry_run.score_amazon_listing_candidate(normalized)
    risk_scan = dry_run.scan_title_risk(normalized.get("title", ""))
    gate = dry_run.exact_same_product_gate(normalized, supplier)
    visual_evidence = build_live_visual_evidence(normalized, supplier, gate)
    gate["visual_evidence"] = visual_evidence
    pricing = dry_run.calculate_pricing(float(dry_run.price_amount(supplier.get("price")))) if supplier else None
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
        and not score["risk_flags"]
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
    elif supplier and pricing and normalized.get("listing_allowed"):
        decision.update(
            {
                "decision": "review_to_user_confirm",
                "collection_eligibility": "needs_review",
                "reasons": [*gate.get("reasons", []), *visual_evidence.get("visual_mismatch_reasons", []), *score["reasons"]],
                "next_action": "user_confirm_before_collection",
                "operational_judgment": "人工确认后采集",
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


def build_decisions(amazon_samples: list[dict[str, Any]], temu: dict[str, Any] | None, suppliers_by_source: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    decisions: list[dict[str, Any]] = []
    for amazon in amazon_samples:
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
            decisions.append(build_live_pair_decision(amazon, supplier))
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
    selected_rows: list[dict[str, Any]] = []
    discarded_rows: list[dict[str, Any]] = []
    eligible_decisions = {"pass", "review_to_user_confirm"}
    for decision in decisions:
        source_platform = decision.get("source_platform")
        source_id = decision.get("source_product_id")
        supplier_id = decision.get("supplier_candidate_id")
        source = source_by_id(result, source_id)
        supplier = supplier_by_id(result, supplier_id)
        is_selectable = (
            decision.get("decision") in eligible_decisions
            and source_platform == "amazon"
            and bool(supplier_id)
            and bool(supplier.get("product_url"))
        )
        if is_selectable:
            selected_rows.append(
                {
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
            )
            continue
        reason = "not_collection_candidate"
        if source_platform == "temu":
            reason = "temu_reference_only_never_enters_collection"
        elif decision.get("decision") == "reject":
            reason = "decision_reject"
        elif source_platform == "amazon" and decision.get("decision") in eligible_decisions and not supplier.get("product_url"):
            reason = "missing_1688_product_url_for_scene6"
        discarded_rows.append(
            {
                "decision_id": decision.get("decision_id"),
                "source_product_id": source_id,
                "source_platform": source_platform,
                "supplier_candidate_id": supplier_id,
                "decision": decision.get("decision"),
                "discard_reason": reason,
                "listing_policy": decision.get("listing_policy"),
                "reference_only": source_platform == "temu",
                "requires_user_confirmation": False,
                "publish_allowed": False,
            }
        )
    return {
        "schema_version": "koko_running.v1_0_0.scene6_collection_queue.v1",
        "generated_at": now_iso(),
        "source_result_path": str(RESULT_PATH.relative_to(HERE)),
        "selected_count": len(selected_rows),
        "discarded_count": len(discarded_rows),
        "requires_user_confirmation": True,
        "publish_allowed": False,
        "live_collection_attempted": False,
        "selected_rows": selected_rows,
        "discarded_rows": discarded_rows,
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


def assess_dianxiaomi_handoff(result: dict[str, Any], decisions: list[dict[str, Any]]) -> None:
    pass_decisions = [item for item in decisions if item.get("source_platform") == "amazon" and item.get("decision") == "pass"]
    review_decisions = [
        item
        for item in decisions
        if item.get("source_platform") == "amazon" and item.get("decision") in {"review_to_user_confirm", "review"}
    ]
    handoff = result["dianxiaomi_handoff"]
    adspower_keys = result["preflight"]["dotenv_related_key_names"].get(".env.local", [])
    handoff["redacted_evidence"]["adspower_key_names_present"] = adspower_keys
    handoff["redacted_evidence"]["dianxiaomi_safe_api_or_queue_entry"] = str(KOKO_SCENE6_WRAPPER)
    handoff["redacted_evidence"]["safe_live_entry_found"] = KOKO_SCENE6_WRAPPER.exists()
    handoff["redacted_evidence"]["entrypoint_found"] = KOKO_SCENE6_WRAPPER.exists()
    handoff["redacted_evidence"]["entrypoint_path"] = str(KOKO_SCENE6_WRAPPER)
    handoff_candidates = [*pass_decisions, *review_decisions]
    if handoff_candidates:
        queue = build_scene6_collection_queue(result, decisions)
        SCENE6_COLLECTION_QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SCENE6_COLLECTION_QUEUE_PATH.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        preconfirm_evidence = run_scene6_preconfirm(SCENE6_COLLECTION_QUEUE_PATH)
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
    if not pass_decisions:
        handoff.update(
            {
                "attempted": False,
                "status": "blocked",
                "result_id_or_blocker": "no_pass_product_for_live_collection_attempt",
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
    reached_live_decision = bool(amazon_samples and suppliers and decisions)
    if reached_live_decision and not result["blockers"] and result["live_collection_result"] in {"queued", "draft_created"}:
        result["status"] = "pass"
    elif reached_live_decision:
        result["status"] = "partial"
    else:
        result["status"] = "blocked"
    result["live_business_actions_executed"] = result["live_collection_result"] in {"queued", "draft_created"}
    result["secret_values_printed"] = False
    return result


def render_report(result: dict[str, Any]) -> str:
    collection = result["live_collection_result"]
    if result["status"] == "pass":
        conclusion = "live 链路已跑通到真实数据决策，且没有记录到阻塞项。"
    elif result["status"] == "partial":
        conclusion = "live 数据获取与决策已有 evidence；Koko Scene6 店小秘采集入口已内化到 Koko package，但真实采集等待用户确认。"
    else:
        conclusion = "live 交付候选被阻塞，未达到真实 Amazon + 1688 + 决策闭环。"
    lines = [
        "# Koko Running v1.0.0 Live Value-Loop Report",
        "",
        "## 业务结论",
        "",
        f"- 当前状态：`{result['status']}`。",
        f"- 结论：{conclusion}",
        f"- Sorftime Amazon live：`{result['sorftime_amazon_call']['status']}`。",
        f"- Amazon samples：`{result['amazon_sample_count']}` / sample_limit `{result['sample_limit']}`。",
        f"- Temu live reference：`{result['temu_call']['status']}`，门禁为 `reference_only`，不进入采集。",
        f"- 1688 live recall：`{result['supplier_recall_call']['status']}`，候选数 `{result['supplier_recall_call']['candidate_count']}`。",
        f"- 店小秘 live collection：`{collection}`；business action executed=`{result['live_business_actions_executed']}`。",
        "",
        "## Decisions",
        "",
    ]
    if not result["decisions"]:
        lines.append("- No decision output.")
    for item in result["decisions"]:
        reasons = "; ".join(item.get("reasons") or ["none"])
        gate = item.get("exact_same_product_gate", {})
        lines.append(
            f"- `{item['source_product_id']}` / `{item['source_platform']}`: decision `{item['decision']}`, "
            f"judgment `{item['operational_judgment']}`, score `{item['score']}`, exact gate `{gate.get('gate_status')}`. Reasons: {reasons}"
        )
    lines.extend(["", "## Live Evidence", ""])
    for key in ("sorftime_amazon_call", "temu_call", "supplier_recall_call"):
        call = result[key]
        lines.append(
            f"- `{key}` attempted=`{call['attempted']}` status=`{call['status']}` tool=`{call['tool']}` "
            f"calls=`{call['call_count']}` samples=`{call['sample_count']}` blocker=`{call.get('blocker') or 'none'}`"
        )
    lines.extend(["", "## Per Sample Evidence", ""])
    for item in result.get("per_sample_evidence", []):
        lines.append(
            f"- `{item.get('source_product_id')}` suppliers=`{item.get('supplier_candidate_count')}` "
            f"decision=`{item.get('decision')}` blocker=`{item.get('blocker') or 'none'}`"
        )
    lines.extend(
        [
            "",
            "## Boundaries",
            "",
            "- `mode=live`, `dry_run=false`。",
            "- Temu 永远 `reference_only`，没有进入店小秘采集队列。",
            "- `review_to_user_confirm` 只进入用户确认队列，不等于 pass，不触发自动采集。",
            "- Koko Scene6 店小秘采集入口仅执行未确认态验证；没有传 `--user-confirmed`。",
            "- 未发布真实商品。",
            "- 未打印或写入任何密钥值；产物只保留 key 名称和 redacted shape。",
            "",
            "## Blockers / User Action",
            "",
        ]
    )
    if result["blockers"]:
        lines.extend(f"- {item}" for item in result["blockers"])
    else:
        lines.append("- none")
    if result["user_action_required"]:
        lines.extend(["", "需要老方处理：", *[f"- {item}" for item in result["user_action_required"]]])
    return "\n".join(lines) + "\n"


def live_index(result: dict[str, Any]) -> dict[str, Any]:
    recommended = [item for item in result["decisions"] if item.get("decision") == "pass"]
    reference = [item for item in result["decisions"] if item.get("source_platform") == "temu"]
    blocked = result["status"] != "pass"
    return {
        "package_version": "1.0.0",
        "package_type": "user_live_delivery_package",
        "intended_recipient": "shirley_lao_fang_acceptance",
        "mode": "live",
        "dry_run": False,
        "blocked": blocked,
        "status": result["status"],
        "live_network_called": result["live_network_called"],
        "live_business_actions_executed": result["live_business_actions_executed"],
        "live_collection_result": result["live_collection_result"],
        "amazon_sample_count": result.get("amazon_sample_count", 0),
        "sample_limit": result.get("sample_limit"),
        "dianxiaomi_handoff_payload": result["dianxiaomi_handoff"].get("handoff_payload_path"),
        "scene6_collection_queue": result["dianxiaomi_handoff"].get("collection_queue_path"),
        "scene6_preconfirm_result": result["dianxiaomi_handoff"].get("preconfirm_result_path"),
        "scene6_preconfirm_report": result["dianxiaomi_handoff"].get("preconfirm_report_path"),
        "source_result_path": "out/koko_v100_live_value_loop_result.json",
        "source_report_path": "out/koko_v100_live_value_loop_report.md",
        "recommended_collection": [
            {
                "source_product_id": item["source_product_id"],
                "supplier_candidate_id": item.get("supplier_candidate_id"),
                "queue_eligible": item.get("queue_eligible"),
                "dianxiaomi_handoff": result["dianxiaomi_handoff"]["status"],
            }
            for item in recommended
        ],
        "reference_only": [
            {
                "source_product_id": item["source_product_id"],
                "listing_policy": item["listing_policy"],
                "queue_eligible": item["queue_eligible"],
            }
            for item in reference
        ],
        "blockers": result["blockers"],
        "user_action_required": result["user_action_required"],
        "secret_values_printed": False,
        "acceptance_boundary": {
            "temu_reference_only": True,
            "no_publish": True,
            "no_secret_values": True,
            "shirley_final_judgment_required": True,
        },
    }


def render_live_package_md(result: dict[str, Any], filename: str) -> str:
    if filename == "README.md":
        title = "# Koko Running v1.0.0 Live Delivery Package"
    elif filename == "live_delivery_summary.md":
        title = "# Live Delivery Summary"
    elif filename == "live_acceptance_checklist.md":
        title = "# Live Acceptance Checklist"
    else:
        title = "# Live Delivery Report"
    lines = [
        title,
        "",
        f"- Status: `{result['status']}`",
        f"- Mode: `live`",
        f"- Dry run: `false`",
        f"- Live network called: `{result['live_network_called']}`",
        f"- Live collection result: `{result['live_collection_result']}`",
        f"- Sorftime Amazon: `{result['sorftime_amazon_call']['status']}`",
        f"- Temu: `{result['temu_call']['status']}` / `reference_only`",
        f"- 1688 recall: `{result['supplier_recall_call']['status']}`",
        f"- Dianxiaomi handoff: `{result['dianxiaomi_handoff']['status']}`",
        "",
        "## Boundary",
        "",
        "- Temu reference only; no Temu item entered collection.",
        "- Review candidates are waiting for user confirmation; they are not pass.",
        "- Scene6/Dianxiaomi preconfirm ran without --user-confirmed.",
        "- No product was published.",
        "- No secret values are included.",
        "- This package is evidence for Shirley; it does not claim final acceptance.",
        "",
        "## Blockers",
        "",
    ]
    lines.extend(f"- {item}" for item in (result["blockers"] or ["none"]))
    if filename == "live_acceptance_checklist.md":
        lines.extend(
            [
                "",
                "## Checklist",
                "",
                "- [ ] Shirley confirms live evidence is sufficient.",
                "- [ ] 老方 confirms any required 1688 or Dianxiaomi user action.",
                "- [ ] No secret values are present in artifacts.",
                "- [ ] Temu remains reference_only.",
                "- [ ] No publish action was executed.",
            ]
        )
    return "\n".join(lines) + "\n"


def write_outputs(result: dict[str, Any]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")
    result["artifacts_written"] = [
        str(RESULT_PATH.relative_to(HERE)),
        str(REPORT_PATH.relative_to(HERE)),
    ]
    payload_path = result.get("dianxiaomi_handoff", {}).get("handoff_payload_path")
    if payload_path:
        result["artifacts_written"].append(payload_path)
    for artifact_key in ("collection_queue_path", "preconfirm_result_path", "preconfirm_report_path"):
        artifact_path = result.get("dianxiaomi_handoff", {}).get(artifact_key)
        if artifact_path:
            result["artifacts_written"].append(artifact_path)
    for decision in result.get("decisions", []):
        contact = (decision.get("visual_evidence") or {}).get("contact_sheet_path")
        if contact:
            result["artifacts_written"].append(contact)
    if result["sources"] and result["supplier_candidates"] and result["decisions"]:
        LIVE_PACKAGE_DIR.mkdir(parents=True, exist_ok=True)
        index = live_index(result)
        files = {
            "README.md": render_live_package_md(result, "README.md"),
            "live_delivery_report.md": render_live_package_md(result, "live_delivery_report.md"),
            "live_delivery_summary.md": render_live_package_md(result, "live_delivery_summary.md"),
            "live_acceptance_checklist.md": render_live_package_md(result, "live_acceptance_checklist.md"),
            "live_delivery_index.json": json.dumps(index, ensure_ascii=False, indent=2) + "\n",
        }
        for name, content in files.items():
            (LIVE_PACKAGE_DIR / name).write_text(content, encoding="utf-8")
            result["artifacts_written"].append(str((LIVE_PACKAGE_DIR / name).relative_to(HERE)))
        RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_live_value_loop() -> dict[str, Any]:
    result = default_result()
    tool_names = discover_sorftime_tools()
    amazon_samples: list[dict[str, Any]] = []
    temu: dict[str, Any] | None = None
    if not tool_names:
        result["blockers"].append("sorftime_mcp_discovery_missing_or_not_connected")
    try:
        server_name, server, server_cfg = connect_sorftime()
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
    except Exception as exc:
        warning = sanitize_scalar(str(exc))
        result["sorftime_amazon_call"].update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [warning]})
        result["temu_call"].update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [warning]})
    suppliers_by_source = run_1688_live_recall_for_samples(result, amazon_samples)
    suppliers = [supplier for items in suppliers_by_source.values() for supplier in items]
    decisions = build_decisions(amazon_samples, temu, suppliers_by_source)
    return finalize_result(result, amazon_samples, temu, suppliers, decisions)


def main() -> int:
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
