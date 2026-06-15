from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
API_PATH = PACKAGE_DIR / "koko_agent_api.py"


def load_agent_api():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_agent_api", API_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_agent_api_exposes_review_state_and_artifact_summary():
    api = load_agent_api()
    state = api.review_state()
    artifacts = api.delivery_artifacts()

    assert state["schema_version"] == "koko_running.v1_0_0.review_workbench_state.v1"
    assert "rows" in state
    assert artifacts["result_path"].endswith("out/koko_v100_live_value_loop_result.json")
    assert "artifacts_written" in artifacts


def test_agent_api_replay_uses_current_python_interpreter(monkeypatch):
    api = load_agent_api()
    commands: list[list[str]] = []

    def fake_run(command, **kwargs):
        commands.append(command)

        class Completed:
            returncode = 0
            stdout = '{"status":"partial"}\n'
            stderr = ""

        return Completed()

    monkeypatch.setattr(api.subprocess, "run", fake_run)

    result = api.run_replay_manual_review()

    assert commands
    assert commands[0][0] == sys.executable
    assert "--replay-manual-review-only" in commands[0]
    assert result["status"] == "partial"
