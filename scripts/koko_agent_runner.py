#!/usr/bin/env python3
"""Koko Agent Runner.

Shared JSON CLI for Codex and Hermes Agent. It does not start WebUI, does not
open ports, and does not duplicate Koko business rules.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_DIR = Path(__file__).resolve().parents[1]
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

import koko_agent_api  # noqa: E402


def print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def load_json_arg(raw: str) -> dict[str, Any]:
    if not raw:
        return {}
    path = Path(raw)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return json.loads(raw)


def compact_review_state(state: dict[str, Any]) -> dict[str, Any]:
    summary = state.get("summary") or {}
    return {
        "schema_version": state.get("schema_version"),
        "rows": len(state.get("rows") or []),
        "eligible": summary.get("review_candidate_count", 0),
        "selected": summary.get("selected_count", 0),
        "dianxiaomi_status": summary.get("dianxiaomi_status"),
        "paths": state.get("paths") or {},
        "safe_boundary": state.get("safe_boundary") or {},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Koko commands from Codex or Hermes Agent.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("check", help="Check local runner environment.")
    subparsers.add_parser("review-state", help="Return compact review state.")
    subparsers.add_parser("artifacts", help="Return delivery artifact paths and status.")

    replay_parser = subparsers.add_parser("replay", help="Replay manual review verdicts.")
    replay_parser.add_argument("--result-path", default="", help="Optional result JSON path for replay.")

    live_parser = subparsers.add_parser("live", help="Run live value loop with passthrough args.")
    live_parser.add_argument("live_args", nargs=argparse.REMAINDER, help="Arguments passed to koko_v100_live_value_loop.py")

    verdict_parser = subparsers.add_parser("save-verdicts", help="Save manual review verdicts from JSON or file.")
    verdict_parser.add_argument("--json", default="", help="JSON object or path. Format: {row_id: {same_product_verdict, compliance_verdict, note}}")
    verdict_parser.add_argument("--reviewer", default="agent_runner")

    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            print_json(koko_agent_api.runtime_check())
            return 0
        if args.command == "review-state":
            print_json(compact_review_state(koko_agent_api.review_state()))
            return 0
        if args.command == "artifacts":
            print_json(koko_agent_api.delivery_artifacts())
            return 0
        if args.command == "replay":
            print_json(koko_agent_api.run_replay_manual_review(args.result_path or None))
            return 0
        if args.command == "live":
            live_args = list(args.live_args or [])
            if live_args and live_args[0] == "--":
                live_args = live_args[1:]
            print_json(koko_agent_api.run_live_value_loop(live_args))
            return 0
        if args.command == "save-verdicts":
            if not args.json:
                raise ValueError("--json is required for save-verdicts")
            print_json(koko_agent_api.save_manual_verdicts(load_json_arg(args.json), reviewer=args.reviewer))
            return 0
    except Exception as exc:
        print_json({"status": "error", "message": str(exc), "command": args.command})
        return 2
    print_json({"status": "error", "message": f"unknown command: {args.command}"})
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
