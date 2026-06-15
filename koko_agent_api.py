"""Stable local API for Hermes Agent, Codex, and desktop runners."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import koko_review_service


PACKAGE_DIR = Path(__file__).resolve().parent
LIVE_LOOP_SCRIPT = PACKAGE_DIR / "koko_v100_live_value_loop.py"
RESULT_PATH = PACKAGE_DIR / "out" / "koko_v100_live_value_loop_result.json"
REPORT_PATH = PACKAGE_DIR / "out" / "koko_v100_live_value_loop_report.md"
OPERATIONAL_REPORT_PATH = PACKAGE_DIR / "out" / "koko_v100_operational_decision_report.md"
REVIEW_DESK_SCRIPT = PACKAGE_DIR / "scripts" / "koko_review_desk.py"


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def run_replay_manual_review(result_path: str | Path | None = None) -> dict[str, Any]:
    command = [sys.executable, str(LIVE_LOOP_SCRIPT), "--replay-manual-review-only"]
    if result_path:
        command.extend(["--replay-result-path", str(result_path)])
    completed = subprocess.run(command, cwd=str(PACKAGE_DIR.parents[2]), text=True, capture_output=True, check=False)
    payload: dict[str, Any] = {}
    if completed.stdout.strip():
        try:
            payload = json.loads(completed.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError:
            payload = {}
    return {
        "status": payload.get("status") or ("ok" if completed.returncode == 0 else "error"),
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "result_path": str(RESULT_PATH),
        "report_path": str(REPORT_PATH),
        "operational_report_path": str(OPERATIONAL_REPORT_PATH),
        "summary": payload,
    }


def run_live_value_loop(args: list[str] | None = None) -> dict[str, Any]:
    command = [sys.executable, str(LIVE_LOOP_SCRIPT), *(args or [])]
    completed = subprocess.run(command, cwd=str(PACKAGE_DIR.parents[2]), text=True, capture_output=True, check=False)
    payload: dict[str, Any] = {}
    if completed.stdout.strip():
        try:
            payload = json.loads(completed.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError:
            payload = {}
    return {
        "status": payload.get("status") or ("ok" if completed.returncode == 0 else "error"),
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "result_path": str(RESULT_PATH),
        "report_path": str(REPORT_PATH),
        "operational_report_path": str(OPERATIONAL_REPORT_PATH),
        "summary": payload,
    }


def runtime_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "python_executable": sys.executable,
        "package_dir": str(PACKAGE_DIR),
        "live_loop_script_exists": LIVE_LOOP_SCRIPT.exists(),
        "review_desk_script_exists": REVIEW_DESK_SCRIPT.exists(),
        "result_exists": RESULT_PATH.exists(),
        "report_exists": REPORT_PATH.exists(),
        "operational_report_exists": OPERATIONAL_REPORT_PATH.exists(),
        "review_state_available": bool(review_state().get("schema_version")),
        "transport": "local_json_cli",
        "webui_required": False,
        "port_required": False,
    }


def review_state() -> dict[str, Any]:
    return koko_review_service.build_state()


def save_manual_verdicts(row_verdicts: dict[str, Any], reviewer: str = "agent") -> dict[str, Any]:
    return koko_review_service.save_manual_verdicts(row_verdicts, reviewer=reviewer)


def delivery_artifacts() -> dict[str, Any]:
    result = read_json(RESULT_PATH, {})
    return {
        "result_path": str(RESULT_PATH),
        "report_path": str(REPORT_PATH),
        "operational_report_path": str(OPERATIONAL_REPORT_PATH),
        "live_collection_result": result.get("live_collection_result"),
        "dianxiaomi_status": (result.get("dianxiaomi_handoff") or {}).get("status"),
        "artifacts_written": result.get("artifacts_written") or [],
    }


__all__ = [
    "delivery_artifacts",
    "review_state",
    "run_live_value_loop",
    "run_replay_manual_review",
    "save_manual_verdicts",
    "runtime_check",
]
