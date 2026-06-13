#!/usr/bin/env python3
"""Single-sample live schema probe for Koko Running v1.0.0."""

from __future__ import annotations

import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P0_DIR = HERE.parent / "p0-implementation"
OUT_DIR = HERE / "out"
RESULT_PATH = OUT_DIR / "koko_v100_live_schema_probe_result.json"
REPORT_PATH = OUT_DIR / "koko_v100_live_schema_probe_report.md"
SHAPES_PATH = OUT_DIR / "koko_v100_live_schema_probe_shapes.json"
DISCOVERY_PATH = P0_DIR / "sorftime_mcp_discovery.json"
ALI1688_SAMPLE_PATH = P0_DIR / "ali1688_image_search_mcp_sample_result.json"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from koko_field_mapping_adapter import (  # noqa: E402
    build_dianxiaomi_queue_item,
    normalize_1688_supplier_candidate,
    normalize_amazon_source,
    normalize_temu_reference,
)
import koko_v100_value_loop_dry_run as dry_run  # noqa: E402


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
        ]
    ),
    re.IGNORECASE,
)

PROBE_NAMES = (
    "amazon",
    "temu",
    "aliprice_reverse_lookup",
    "ali1688",
    "dianxiaomi_queue_dry_run",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _probe(tool: str = "") -> dict[str, Any]:
    return {
        "attempted": False,
        "status": "blocked",
        "source_tool_or_endpoint_redacted": tool,
        "raw_shape_summary": {},
        "normalized_preview": {},
        "pending_mapping_updates": [],
        "warnings": [],
        "blocker": "",
    }


def _default_result() -> dict[str, Any]:
    return {
        "schema_version": "koko_running.v1_0_0.live_schema_probe.v1",
        "run_id": f"koko-live-schema-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}",
        "generated_at": _now(),
        "dry_run": True,
        "live_probe_attempted": False,
        "live_network_called": False,
        "live_business_actions_executed": False,
        "max_samples_or_items": 1,
        "max_products": 1,
        "max_reopen_per_product": 0,
        "secret_values_printed": False,
        "secret_files_read": True,
        "secret_files_read_detail": [
            {
                "basename": ".env",
                "reason": "Hermes MCP config loader may read local env placeholders; only filenames and key names are reported.",
            }
        ],
        "scripts_modified": True,
        "status": "blocked",
        "block_reason": "missing_config_or_tooling",
        "next_action": "Keep dry-run adapter state; provide a safe live MCP/tool entry or credentials for a one-sample retry.",
        "preflight": preflight_summary(),
        "probes": {name: _probe() for name in PROBE_NAMES},
    }


def preflight_summary() -> dict[str, Any]:
    related_env = sorted(
        name
        for name in os.environ
        if any(part in name.lower() for part in ("sorftime", "mcp", "koko", "amazon", "temu", "aliprice", "1688", "dianxiaomi"))
    )
    artifacts = [
        DISCOVERY_PATH,
        P0_DIR / "sorftime_live_probe_p0.py",
        P0_DIR / "sorftime_live_probe_result.json",
        ALI1688_SAMPLE_PATH,
        HERE / "koko_v100_value_loop_dry_run.py",
    ]
    config_files = [Path.home() / ".hermes" / "config.yaml", Path.home() / ".hermes" / ".env"]
    return {
        "operator_authorization": True,
        "operator_name_redacted": "authorized operator via Shirley",
        "env_names_present": related_env,
        "dotenv_related_key_names": _dotenv_related_key_names(Path.home() / ".hermes" / ".env"),
        "config_files": [{"basename": path.name, "exists": path.exists()} for path in config_files],
        "discovery_artifacts": [{"path": str(path.relative_to(ROOT)), "exists": path.exists()} for path in artifacts],
        "config_values_printed": False,
        "env_values_printed": False,
    }


def _dotenv_related_key_names(path: Path) -> list[str]:
    if not path.exists():
        return []
    keys: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        if any(part in key.lower() for part in ("sorftime", "mcp", "koko", "amazon", "temu", "aliprice", "1688", "dianxiaomi")):
            keys.append(key)
    return sorted(set(keys))


def _sanitize_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    if text.startswith(("http://", "https://")):
        parts = urlsplit(text)
        text = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    text = SENSITIVE_PATTERN.sub("[REDACTED]", text)
    return text[:180]


def _safe_preview(value: Any, depth: int = 0) -> Any:
    if depth >= 2:
        return _shape_type(value)
    if isinstance(value, dict):
        return {str(key): _safe_preview(child, depth + 1) for key, child in list(value.items())[:12]}
    if isinstance(value, list):
        return [_safe_preview(value[0], depth + 1)] if value else []
    return _sanitize_scalar(value)


def _shape_type(value: Any) -> str:
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if value is None:
        return "null"
    return type(value).__name__


def _nested_paths(value: Any, prefix: str = "", depth: int = 0, paths: set[str] | None = None) -> set[str]:
    paths = paths or set()
    if depth >= 3:
        return paths
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            paths.add(path)
            _nested_paths(child, path, depth + 1, paths)
    elif isinstance(value, list) and value:
        path = f"{prefix}[]" if prefix else "[]"
        paths.add(path)
        _nested_paths(value[0], path, depth + 1, paths)
    return paths


def summarize_shape(value: Any, sample_count: int = 1) -> dict[str, Any]:
    top = value[0] if isinstance(value, list) and value else value
    top_keys = sorted(str(key) for key in top) if isinstance(top, dict) else []
    return {
        "top_level_keys": top_keys[:80],
        "nested_key_paths_depth_3": sorted(_nested_paths(top))[:160],
        "field_type_summary": _field_types(top),
        "sample_count": min(sample_count, 1),
        "redacted_example_snippets": _safe_preview(top),
    }


def _field_types(value: Any, prefix: str = "", depth: int = 0, out: dict[str, str] | None = None) -> dict[str, str]:
    out = out or {}
    if depth >= 3:
        return out
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            out[path] = _shape_type(child)
            _field_types(child, path, depth + 1, out)
    elif isinstance(value, list):
        out[prefix or "[]"] = "array"
        if value:
            _field_types(value[0], f"{prefix}[]" if prefix else "[]", depth + 1, out)
    return dict(sorted(out.items())[:160])


def _load_jsonish(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    for _ in range(3):
        if not text or text[0] not in "[{\"":
            return text
        try:
            loaded = json.loads(text)
        except json.JSONDecodeError:
            return value
        if not isinstance(loaded, str):
            return loaded
        text = loaded.strip()
    return text


def _parse_tool_payload(raw: Any) -> Any:
    parsed = _load_jsonish(raw)
    if isinstance(parsed, dict):
        for key in ("structuredContent", "result", "data"):
            if key in parsed:
                return _load_jsonish(parsed[key])
    return parsed


def _score_product_object(obj: dict[str, Any]) -> int:
    keys = {str(key).lower() for key in obj}
    return sum(
        1
        for key in (
            "title",
            "name",
            "productname",
            "product_name",
            "asin",
            "price",
            "url",
            "productid",
            "product_id",
            "image",
            "mainimage",
            "标题",
            "产品asin码",
            "价格",
            "月销量",
        )
        if key in keys
    )


def _iter_dicts(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        found.append(value)
        for child in value.values():
            found.extend(_iter_dicts(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_iter_dicts(child))
    return found


def _best_product_dict(value: Any) -> dict[str, Any] | None:
    candidates = [obj for obj in _iter_dicts(value) if _score_product_object(obj) >= 2]
    return sorted(candidates, key=_score_product_object, reverse=True)[0] if candidates else None


def _pick(raw: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    lowered = {str(key).lower(): key for key in raw}
    for alias in aliases:
        if alias in raw:
            return raw[alias]
        match = lowered.get(alias.lower())
        if match is not None:
            return raw[match]
    return None


def _normalize_amazon_from_live(raw: dict[str, Any]) -> dict[str, Any]:
    source = {
        "source_product_id": _sanitize_scalar(_pick(raw, ("source_product_id", "product_id", "asin", "productId", "产品ASIN码", "商品ID"))) or "amazon-live-shape-unknown",
        "source_platform": "amazon",
        "title": _sanitize_scalar(_pick(raw, ("title", "name", "productName", "product_title", "标题", "商品标题"))),
        "image_url": _sanitize_scalar(_pick(raw, ("image_url", "mainImage", "main_image", "image", "thumbnail", "图片", "主图"))) or "https://example.invalid/redacted-amazon-image",
        "product_url": _sanitize_scalar(_pick(raw, ("product_url", "url", "link", "productUrl", "产品链接"))) or "https://example.invalid/redacted-amazon-product",
        "price": _sanitize_scalar(_pick(raw, ("price", "priceText", "salePrice", "sellingPrice", "价格"))) or "pending_mapping",
        "category": _sanitize_scalar(_pick(raw, ("category", "categoryName", "nodeName", "类目", "分类"))),
        "evidence": {"source": "live_schema_probe", "mode": "shape_only"},
    }
    return normalize_amazon_source(source)


def _normalize_temu_from_live(raw: dict[str, Any]) -> dict[str, Any]:
    source = {
        "source_product_id": _sanitize_scalar(_pick(raw, ("source_product_id", "product_id", "productId", "id", "商品ID"))) or "temu-live-shape-unknown",
        "source_platform": "temu",
        "title": _sanitize_scalar(_pick(raw, ("title", "name", "productName", "product_title", "标题", "商品标题"))),
        "image_url": _sanitize_scalar(_pick(raw, ("image_url", "mainImage", "main_image", "image", "thumbnail", "图片", "主图"))) or "https://example.invalid/redacted-temu-image",
        "product_url": _sanitize_scalar(_pick(raw, ("product_url", "url", "link", "productUrl", "商品链接"))) or "https://example.invalid/redacted-temu-product",
        "price": _sanitize_scalar(_pick(raw, ("price", "priceText", "salePrice", "sellingPrice", "价格"))) or "pending_mapping",
        "category": _sanitize_scalar(_pick(raw, ("category", "categoryName", "nodeName", "类目", "分类"))),
        "evidence": {"source": "live_schema_probe", "mode": "shape_only"},
    }
    normalized = normalize_temu_reference(source)
    normalized["listing_policy"] = "reference_only"
    normalized["collection_eligibility"] = "not_eligible"
    normalized["listing_allowed"] = False
    return normalized


def _load_discovery() -> dict[str, Any]:
    if not DISCOVERY_PATH.exists():
        return {}
    data = json.loads(DISCOVERY_PATH.read_text(encoding="utf-8"))
    return data if data.get("status") == "connected" else {}


def _tool_names(discovery: dict[str, Any]) -> set[str]:
    return {tool["name"] for tool in discovery.get("tools", [])}


def _redacted_tool(server_name: str, tool_name: str) -> str:
    return f"mcp://{server_name}/{tool_name}"


def _connect_sorftime() -> tuple[str, Any, dict[str, Any]]:
    mcp_tool = __import__("tools.mcp_tool", fromlist=["_load_mcp_config"])
    servers = mcp_tool._load_mcp_config()
    server_name = "sorftime" if "sorftime" in servers else ""
    if not server_name:
        for name in servers:
            if "sorftime" in name.lower():
                server_name = name
                break
    if not server_name:
        raise RuntimeError("Sorftime MCP server is not configured.")
    server_cfg = servers[server_name]
    mcp_tool.register_mcp_servers({server_name: server_cfg})
    with mcp_tool._lock:
        server = mcp_tool._servers.get(server_name)
    if not server or not server.session:
        raise RuntimeError("Sorftime MCP server did not connect.")
    return server_name, server, server_cfg


def _mcp_call(server: Any, tool_name: str, payload: dict[str, Any], timeout: float) -> Any:
    mcp_tool = __import__("tools.mcp_tool", fromlist=["_run_on_mcp_loop"])

    async def _call() -> Any:
        async with server._rpc_lock:
            result = await server.session.call_tool(tool_name, arguments=payload)
        if result.isError:
            text = "\n".join(block.text for block in (result.content or []) if hasattr(block, "text"))
            raise RuntimeError(SENSITIVE_PATTERN.sub("[REDACTED]", text or "MCP tool returned an error"))
        structured = getattr(result, "structuredContent", None)
        if structured is not None:
            return structured
        return "\n".join(block.text for block in (result.content or []) if hasattr(block, "text") and block.text)

    return mcp_tool._run_on_mcp_loop(_call, timeout=timeout)


def _mark_live(result: dict[str, Any]) -> None:
    result["dry_run"] = False
    result["live_probe_attempted"] = True
    result["live_network_called"] = True


def _attempt_sorftime_probe(
    result: dict[str, Any],
    server_name: str,
    server: Any,
    server_cfg: dict[str, Any],
    probe_name: str,
    tool_name: str,
    payload: dict[str, Any],
    normalizer,
    pending_updates: list[str],
) -> dict[str, Any] | None:
    probe = result["probes"][probe_name]
    probe["source_tool_or_endpoint_redacted"] = _redacted_tool(server_name, tool_name)
    probe["attempted"] = True
    _mark_live(result)
    try:
        raw = _mcp_call(server, tool_name, payload, float(server_cfg.get("timeout") or 120))
        parsed = _parse_tool_payload(raw)
        sample = _best_product_dict(parsed)
        if not sample:
            probe.update(
                {
                    "status": "blocked",
                    "raw_shape_summary": summarize_shape(parsed, 1),
                    "blocker": "no_recognizable_product_object",
                    "pending_mapping_updates": ["pending_mapping remains: live payload did not expose a recognizable product object."],
                }
            )
            return None
        normalized = normalizer(sample)
        probe.update(
            {
                "status": "passed",
                "raw_shape_summary": summarize_shape(sample, 1),
                "normalized_preview": _safe_preview(normalized),
                "pending_mapping_updates": pending_updates,
            }
        )
        return normalized
    except Exception as exc:
        probe.update(
            {
                "status": "blocked",
                "blocker": type(exc).__name__,
                "warnings": [SENSITIVE_PATTERN.sub("[REDACTED]", str(exc))[:300]],
                "pending_mapping_updates": ["pending_mapping remains: live call did not complete with usable shape evidence."],
            }
        )
        return None


def _blocked(probe: dict[str, Any], reason: str, tool: str = "") -> None:
    probe.update(
        {
            "attempted": False,
            "status": "blocked",
            "source_tool_or_endpoint_redacted": tool,
            "blocker": reason,
            "pending_mapping_updates": ["pending_mapping remains: no safe live entry was available for this probe."],
        }
    )


def _dianxiaomi_dry_run_probe(result: dict[str, Any], amazon: dict[str, Any] | None) -> None:
    probe = result["probes"]["dianxiaomi_queue_dry_run"]
    probe["attempted"] = True
    probe["source_tool_or_endpoint_redacted"] = "local://koko_field_mapping_adapter.build_dianxiaomi_queue_item"
    try:
        records = dry_run.normalized_field_mapping_records()
        supplier = records["supplier_candidate"]
        if amazon is None:
            amazon = dry_run.apply_listing_policy(records["amazon_source"])
        supplier["offer_id"] = supplier["supplier_candidate_id"]
        decision = dry_run.decide(amazon, supplier)
        decision["exact_same_product_gate"]["status"] = "pass"
        decision["decision"] = "pass"
        decision["collection_eligibility"] = "eligible"
        item = build_dianxiaomi_queue_item(decision, supplier)
        probe.update(
            {
                "status": "passed",
                "raw_shape_summary": summarize_shape(item, 1),
                "normalized_preview": _safe_preview(item),
                "pending_mapping_updates": [
                    "dianxiaomi_payload remains pending_mapping: this probe intentionally generated only a local dry-run queue item."
                ],
                "warnings": ["No Dianxiaomi live collection/import/publish call was made."],
            }
        )
    except Exception as exc:
        probe.update({"status": "blocked", "blocker": type(exc).__name__, "warnings": [str(exc)[:300]]})


def _ali1688_artifact_probe(result: dict[str, Any]) -> None:
    probe = result["probes"]["ali1688"]
    if not ALI1688_SAMPLE_PATH.exists():
        _blocked(probe, "missing_safe_1688_entry_or_artifact", "artifact://ali1688_image_search_mcp_sample_result.json")
        return
    data = json.loads(ALI1688_SAMPLE_PATH.read_text(encoding="utf-8"))
    candidates = data.get("candidates") or []
    if not candidates:
        _blocked(probe, "no_1688_candidate_in_existing_artifact", "artifact://ali1688_image_search_mcp_sample_result.json")
        return
    normalized = normalize_1688_supplier_candidate(candidates[0])
    probe.update(
        {
            "attempted": True,
            "status": "passed",
            "source_tool_or_endpoint_redacted": "artifact://ali1688_image_search_mcp_sample_result.json",
            "raw_shape_summary": summarize_shape(candidates[0], 1),
            "normalized_preview": _safe_preview(normalized),
            "pending_mapping_updates": [
                "search_trace remains pending_mapping: reused prior safe single-sample 1688 artifact, no new live 1688 call."
            ],
            "warnings": ["Existing artifact evidence was reused to avoid captcha or verification-control browser probing."],
        }
    )


def _aliprice_probe(result: dict[str, Any]) -> None:
    probe = result["probes"]["aliprice_reverse_lookup"]
    _blocked(probe, "missing_safe_aliprice_live_tool_or_fixture", "unconfigured://aliprice_reverse_lookup")


def run_probe() -> dict[str, Any]:
    result = _default_result()
    discovery = _load_discovery()
    names = _tool_names(discovery)

    if os.environ.get("KOKO_LIVE_SCHEMA_PROBE_DISABLE_LIVE") == "1":
        for name in ("amazon", "temu"):
            _blocked(result["probes"][name], "live_probe_disabled_by_test_environment", "mcp://sorftime")
        _aliprice_probe(result)
        _ali1688_artifact_probe(result)
        _dianxiaomi_dry_run_probe(result, None)
        finalize_status(result)
        return result

    server_name = ""
    server = None
    server_cfg: dict[str, Any] = {}
    if {"product_search", "potential_product"} & names or {"temu_product_search_from_name", "temu_product_search"} & names:
        try:
            server_name, server, server_cfg = _connect_sorftime()
        except Exception as exc:
            for name in ("amazon", "temu"):
                _blocked(result["probes"][name], "missing_config_or_tooling", "mcp://sorftime")
                result["probes"][name]["warnings"] = [SENSITIVE_PATTERN.sub("[REDACTED]", str(exc))[:300]]

    amazon: dict[str, Any] | None = None
    if server is not None:
        if "product_search" in names:
            amazon = _attempt_sorftime_probe(
                result,
                server_name,
                server,
                server_cfg,
                "amazon",
                "product_search",
                {"searchName": "running waist belt", "page": 1, "amzSite": "US"},
                _normalize_amazon_from_live,
                ["source_metrics can be mapped from observed live Amazon Sorftime keys after adapter hardening."],
            )
        elif "potential_product" in names:
            amazon = _attempt_sorftime_probe(
                result,
                server_name,
                server,
                server_cfg,
                "amazon",
                "potential_product",
                {"searchName": "running waist belt", "page": 1, "amzSite": "US", "delivery_type": "Both"},
                _normalize_amazon_from_live,
                ["source_metrics can be mapped from observed live Amazon Sorftime keys after adapter hardening."],
            )
        else:
            _blocked(result["probes"]["amazon"], "missing_amazon_sorftime_tool", "mcp://sorftime")

        if "temu_product_search_from_name" in names:
            _attempt_sorftime_probe(
                result,
                server_name,
                server,
                server_cfg,
                "temu",
                "temu_product_search_from_name",
                {"name": "running waist belt", "page": 1, "site": "US"},
                _normalize_temu_from_live,
                ["trend_metrics can be mapped from observed live Temu Sorftime keys; listing remains reference_only/not_eligible."],
            )
        elif "temu_product_search" in names:
            _attempt_sorftime_probe(
                result,
                server_name,
                server,
                server_cfg,
                "temu",
                "temu_product_search",
                {"productId": "running waist belt", "page": 1, "site": "US"},
                _normalize_temu_from_live,
                ["trend_metrics can be mapped from observed live Temu Sorftime keys; listing remains reference_only/not_eligible."],
            )
        else:
            _blocked(result["probes"]["temu"], "missing_temu_sorftime_tool", "mcp://sorftime")
    elif not result["probes"]["amazon"]["blocker"]:
        _blocked(result["probes"]["amazon"], "missing_config_or_tooling", "mcp://sorftime")
        _blocked(result["probes"]["temu"], "missing_config_or_tooling", "mcp://sorftime")

    _aliprice_probe(result)
    _ali1688_artifact_probe(result)
    _dianxiaomi_dry_run_probe(result, amazon)
    finalize_status(result)
    return result


def finalize_status(result: dict[str, Any]) -> None:
    statuses = [probe["status"] for probe in result["probes"].values()]
    if any(status == "failed" for status in statuses):
        result["status"] = "failed"
        result["block_reason"] = "probe_failed"
    elif all(status == "blocked" for status in statuses):
        result["status"] = "blocked"
        result["block_reason"] = "missing_config_or_tooling"
    elif any(status == "blocked" for status in statuses):
        result["status"] = "partial"
        result["block_reason"] = "some_probe_paths_blocked"
    else:
        result["status"] = "passed"
        result["block_reason"] = ""
    if result["live_probe_attempted"]:
        result["dry_run"] = False
    passed = [name for name, probe in result["probes"].items() if probe["status"] == "passed"]
    blocked = [name for name, probe in result["probes"].items() if probe["status"] == "blocked"]
    if blocked:
        result["next_action"] = "Use passed live shapes to harden the adapter; provision safe tooling for blocked probes before replacing remaining pending_mapping."
    else:
        result["next_action"] = "Solidify adapter mappings from the captured shape evidence."
    result["summary"] = {"passed_probes": passed, "blocked_probes": blocked}


def shapes_document(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "koko_running.v1_0_0.live_schema_probe_shapes.v1",
        "run_id": result["run_id"],
        "max_samples_or_items": 1,
        "secret_values_printed": False,
        "live_business_actions_executed": False,
        "shapes": {name: probe["raw_shape_summary"] for name, probe in result["probes"].items()},
    }


def render_report(result: dict[str, Any]) -> str:
    lines = [
        "# Koko Running v1.0.0 Live Schema Probe",
        "",
        f"- Run ID: `{result['run_id']}`",
        f"- Status: `{result['status']}`",
        f"- Dry run: `{result['dry_run']}`",
        f"- Live probe attempted: `{result['live_probe_attempted']}`",
        f"- Live network called: `{result['live_network_called']}`",
        f"- Live business actions executed: `{result['live_business_actions_executed']}`",
        f"- Max samples/items per source class: `{result['max_samples_or_items']}`",
        f"- Secret values printed: `{result['secret_values_printed']}`",
        "",
        "## Probe Summary",
        "",
    ]
    for name in PROBE_NAMES:
        probe = result["probes"][name]
        lines.extend(
            [
                f"### {name}",
                "",
                f"- Attempted: `{probe['attempted']}`",
                f"- Status: `{probe['status']}`",
                f"- Tool/endpoint: `{probe['source_tool_or_endpoint_redacted'] or 'none'}`",
                f"- Blocker: `{probe['blocker'] or 'none'}`",
                f"- Pending updates: `{'; '.join(probe['pending_mapping_updates']) or 'none'}`",
                "",
            ]
        )
    lines.extend(
        [
            "## Boundary Checks",
            "",
            "- Temu remains `reference_only` and `not_eligible` when normalized.",
            "- Dianxiaomi output is local dry-run queue shape only.",
            "- No Dianxiaomi collection, import, publish, account, or store action was executed.",
            "",
            "## Next Action",
            "",
            result["next_action"],
            "",
        ]
    )
    return "\n".join(lines)


def write_outputs(result: dict[str, Any]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    SHAPES_PATH.write_text(json.dumps(shapes_document(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")


def main() -> int:
    result = run_probe()
    write_outputs(result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "live_probe_attempted": result["live_probe_attempted"],
                "live_business_actions_executed": result["live_business_actions_executed"],
                "block_reason": result["block_reason"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
