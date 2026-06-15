from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
RUNNER_PATH = PACKAGE_DIR / "scripts" / "koko_agent_runner.py"


def load_runner():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_agent_runner", RUNNER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_output(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_agent_runner_check_outputs_json_without_ports(capsys):
    runner = load_runner()

    code = runner.main(["check"])
    payload = read_output(capsys)

    assert code == 0
    assert payload["status"] == "ok"
    assert payload["webui_required"] is False
    assert payload["port_required"] is False


def test_agent_runner_review_state_and_artifacts_are_json(capsys):
    runner = load_runner()

    assert runner.main(["review-state"]) == 0
    state = read_output(capsys)
    assert "rows" in state
    assert "safe_boundary" in state

    assert runner.main(["artifacts"]) == 0
    artifacts = read_output(capsys)
    assert artifacts["result_path"].endswith("out/koko_v100_live_value_loop_result.json")


def test_agent_runner_replay_and_live_delegate_to_agent_api(monkeypatch, capsys):
    runner = load_runner()
    calls: list[tuple[str, object]] = []

    def fake_replay(result_path=None):
        calls.append(("replay", result_path))
        return {"status": "partial", "returncode": 0}

    def fake_live(args=None):
        calls.append(("live", args))
        return {"status": "blocked", "returncode": 0, "args": args}

    monkeypatch.setattr(runner.koko_agent_api, "run_replay_manual_review", fake_replay)
    monkeypatch.setattr(runner.koko_agent_api, "run_live_value_loop", fake_live)

    assert runner.main(["replay", "--result-path", "out/result.json"]) == 0
    replay_payload = read_output(capsys)
    assert replay_payload["status"] == "partial"

    assert runner.main(["live", "--", "--amazon-sample-limit", "1"]) == 0
    live_payload = read_output(capsys)
    assert live_payload["args"] == ["--amazon-sample-limit", "1"]
    assert calls == [("replay", "out/result.json"), ("live", ["--amazon-sample-limit", "1"])]


def test_agent_runner_save_verdicts_accepts_inline_json(monkeypatch, capsys):
    runner = load_runner()
    saved: dict = {}

    def fake_save(row_verdicts, reviewer="agent_runner"):
        saved["row_verdicts"] = row_verdicts
        saved["reviewer"] = reviewer
        return {"status": "manual_verdicts_saved", "saved_image_verdict_count": 1}

    monkeypatch.setattr(runner.koko_agent_api, "save_manual_verdicts", fake_save)

    code = runner.main(
        [
            "save-verdicts",
            "--json",
            '{"row-1":{"same_product_verdict":"pass","compliance_verdict":"pass"}}',
            "--reviewer",
            "codex",
        ]
    )
    payload = read_output(capsys)

    assert code == 0
    assert payload["status"] == "manual_verdicts_saved"
    assert saved["row_verdicts"]["row-1"]["same_product_verdict"] == "pass"
    assert saved["reviewer"] == "codex"
