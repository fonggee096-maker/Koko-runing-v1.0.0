#!/usr/bin/env python3
"""Koko Scene6 Dianxiaomi live collection gate."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Any


PACKAGE_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
COLLECTOR_PATH = SCRIPTS_DIR / "dianxiaomi_collect.py"
DEFAULT_OUT = PACKAGE_DIR / "out" / "koko_scene6_dianxiaomi_live_result.json"
DEFAULT_REPORT = PACKAGE_DIR / "out" / "koko_scene6_dianxiaomi_live_report.md"
SCHEMA_VERSION = "koko_running.v1_0_0.scene6_dianxiaomi_live.v1"
DISCOVERED_ENV = (
    "ADSPOWER_API_URL",
    "ADSPOWER_API_KEY",
    "ADSPOWER_USER_ID",
    "COCO_DXM_SCREENSHOT_DIR",
    "DIANXIAOMI_ACCOUNT",
    "DIANXIAOMI_PASSWORD",
    "DXM_ACCOUNT",
    "DXM_PASSWORD",
)
REQUIRED_ENV = ("ADSPOWER_API_KEY", "ADSPOWER_USER_ID")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _compact(value: Any) -> str:
    return " ".join(str(value or "").split())


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if any(marker in lowered for marker in ("password", "token", "cookie", "api_key", "authorization")):
                redacted[str(key)] = "<redacted>"
            else:
                redacted[str(key)] = _sanitize(item)
        return redacted
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, str):
        text = re.sub(r"(?i)(api[_-]?key|token|password|authorization|cookie)=([^&\s]+)", r"\1=<redacted>", value)
        text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1<redacted>", text)
        return text
    return value


def _env_presence() -> dict[str, Any]:
    return {
        "discovered_env_names": list(DISCOVERED_ENV),
        "required_env_names": list(REQUIRED_ENV),
        "present": {key: bool(os.environ.get(key)) for key in DISCOVERED_ENV},
        "env_values_printed": False,
    }


def _is_1688_product_url(value: Any) -> bool:
    text = str(value or "")
    return bool(re.search(r"https?://[^/\s]*(?:detail\.)?(?:m\.)?1688\.com/.*/?offer/|https?://[^/\s]*(?:detail\.)?(?:m\.)?1688\.com/offer/", text) or re.search(r"https?://[^/\s]*1688\.com/[^\s]*offer", text))


def _base_result(queue_path: Path, selected: list[dict[str, Any]], discarded: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "blocked",
        "blocked_reason": "",
        "stage": "scene6_dianxiaomi_live",
        "entrypoint": "koko_owned_package_script",
        "input_queue": str(queue_path),
        "selected_count": len(selected),
        "discarded_count": len(discarded),
        "collection_attempted": False,
        "publish_attempted": False,
        "processed_count": 0,
        "item_results": [],
        "env_presence": _env_presence(),
        "evidence": {
            "collector_path": str(COLLECTOR_PATH),
            "secret_values_printed": False,
        },
        "next_action": "",
    }


def _validate_selected_rows(selected: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    for idx, row in enumerate(selected, start=1):
        prefix = f"selected_rows[{idx}]"
        if row.get("source_platform") != "amazon":
            errors.append(f"{prefix}.source_platform must be amazon")
        if not _is_1688_product_url(row.get("product_url")):
            errors.append(f"{prefix}.product_url must be a 1688 offer URL")
        if row.get("requires_user_confirmation") is not True:
            errors.append(f"{prefix}.requires_user_confirmation must be true")
        if row.get("publish_allowed") is not False:
            errors.append(f"{prefix}.publish_allowed must be false")
    return errors


def _load_collector() -> Any:
    spec = importlib.util.spec_from_file_location("koko_dianxiaomi_collect", COLLECTOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load Koko collector: {COLLECTOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["koko_dianxiaomi_collect"] = module
    spec.loader.exec_module(module)
    return module


def _write_report(result: dict[str, Any], report_path: Path, out_path: Path, command: str) -> None:
    lines = [
        "# Koko Scene6 Dianxiaomi Live Report",
        "",
        "## Summary",
        f"- Status: `{result.get('status')}`",
        f"- Blocked reason: `{result.get('blocked_reason') or 'none'}`",
        f"- Collection attempted: `{result.get('collection_attempted')}`",
        f"- Publish attempted: `{result.get('publish_attempted')}`",
        f"- Selected rows: `{result.get('selected_count')}`",
        "",
        "## Boundary",
        "",
        "- Koko Scene6 店小秘采集入口已内化到 Koko package；真实店小秘采集需要老方确认后才执行。",
        "- 未传 `--user-confirmed` 时只做 queue/preconfirm 合同验证，不执行店小秘采集或发布。",
        "- Temu 来源不得进入 selected_rows。",
        "- No secret values are included.",
        "",
        "## Evidence",
        f"- Result JSON: `{out_path}`",
        f"- Collector: `{COLLECTOR_PATH}`",
        f"- Command: `{command}`",
    ]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def run_collection_queue(queue_path: Path, out_path: Path, report_path: Path, command_log: str = "", user_confirmed: bool = False) -> dict[str, Any]:
    queue = _load_json(queue_path)
    selected = queue.get("selected_rows") or []
    discarded = queue.get("discarded_rows") or []
    result = _base_result(queue_path, selected, discarded)
    command = command_log or "python scripts/koko_scene6_dianxiaomi_live.py --collection-queue <queue>"

    validation_errors = _validate_selected_rows(selected)
    if validation_errors:
        result.update(
            {
                "status": "blocked",
                "blocked_reason": "InvalidCollectionQueue",
                "validation_errors": validation_errors,
                "next_action": "Fix selected_rows so only Amazon rows with 1688 product_url and user confirmation gate are included.",
            }
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(_sanitize(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _write_report(result, report_path, out_path, command)
        return result

    if not user_confirmed:
        result.update(
            {
                "status": "blocked",
                "blocked_reason": "UserConfirmationRequired",
                "collection_attempted": False,
                "publish_attempted": False,
                "next_action": "老方确认 selected_rows 后，才能重新运行本 Koko Scene6 script with --user-confirmed。",
            }
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(_sanitize(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _write_report(result, report_path, out_path, command)
        return result

    missing_env = [key for key in REQUIRED_ENV if not os.environ.get(key)]
    if missing_env:
        result.update(
            {
                "status": "blocked",
                "blocked_reason": "EnvMissing",
                "missing_env": missing_env,
                "next_action": "Configure missing live environment variables before confirmed collection.",
            }
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(_sanitize(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _write_report(result, report_path, out_path, command)
        return result

    collector = _load_collector()
    result["collection_attempted"] = True
    for row in selected:
        raw = await collector.run_dianxiaomi_collect(
            product_url=str(row.get("product_url") or ""),
            store_name=str(row.get("store_name") or ""),
            skip_login=True,
            supplier_origin=str(row.get("supplier_origin_province") or row.get("supplier_origin") or ""),
        )
        item = {
            "source_product_id": row.get("source_product_id") or row.get("asin") or "",
            "product_url": row.get("product_url") or "",
            "status": raw.get("status"),
            "reason": raw.get("reason") or "",
            "alerts": raw.get("alerts") or [],
            "publish_attempted": bool(raw.get("publish_attempted")),
        }
        result["item_results"].append(item)
        result["processed_count"] += 1
        if raw.get("status") != "ok":
            result.update({"status": "blocked", "blocked_reason": raw.get("reason") or "DianxiaomiCollectorBlocked"})
            break
    else:
        result.update({"status": "completed", "blocked_reason": ""})

    result["publish_attempted"] = any(bool(item.get("publish_attempted")) for item in result["item_results"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(_sanitize(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_report(result, report_path, out_path, command)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Koko Scene6 Dianxiaomi live validation from a collection queue.")
    parser.add_argument("--collection-queue", required=True)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--user-confirmed", action="store_true", help="Required for real Dianxiaomi live collection.")
    parser.add_argument("--command-log", default="")
    args = parser.parse_args()
    asyncio.run(
        run_collection_queue(
            Path(args.collection_queue),
            Path(args.out),
            Path(args.report),
            command_log=args.command_log,
            user_confirmed=args.user_confirmed,
        )
    )


if __name__ == "__main__":
    main()
