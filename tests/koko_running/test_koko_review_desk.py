from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
DESK_PATH = PACKAGE_DIR / "scripts" / "koko_review_desk.py"
WINDOWS_LAUNCHER_PATH = PACKAGE_DIR / "scripts" / "run_koko_review_desk_windows.cmd"


def load_review_desk():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_review_desk", DESK_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_review_desk_check_mode_reports_state_without_pyside_dependency(capsys):
    desk = load_review_desk()

    result = desk.main(["--check"])

    captured = capsys.readouterr().out
    payload = ast.literal_eval(captured.strip())
    assert result == 0
    assert payload["界面语言"] == "zh-CN"
    assert payload["默认界面"] == "Tkinter"
    assert payload["default_toolkit"] == "tk"
    assert payload["tkinter_available"] is True
    assert "pyside6_available" in payload
    assert payload["rows"] >= 0
    assert "dianxiaomi_status" in payload


def test_review_desk_helpers_are_port_free_and_local_artifact_aware():
    desk = load_review_desk()
    row = {
        "source_product_id": "B0TEST",
        "source_platform": "amazon",
        "decision": "review_to_user_confirm",
        "title_zh": "测试商品",
    }

    label = desk.row_label(row)
    path = desk.artifact_path_from_url("/artifact/out/live_contact_sheets/test.html")

    assert "B0TEST" in label
    assert "亚马逊 Amazon" in label
    assert "等待用户确认" in label
    assert path == PACKAGE_DIR / "out/live_contact_sheets/test.html"
    assert desk.verdict_label("pass") == "通过"
    assert desk.verdict_label("reject") == "不通过"
    assert desk.verdict_label("") == "待复核"


def test_windows_launcher_uses_same_tk_review_desk_entrypoint():
    content = WINDOWS_LAUNCHER_PATH.read_text(encoding="utf-8")

    assert "koko_review_desk.py" in content
    assert "--toolkit tk" in content
