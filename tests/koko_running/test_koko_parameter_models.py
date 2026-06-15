from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
MODEL_PATH = PACKAGE_DIR / "koko_parameter_models.py"
LIVE_PATH = PACKAGE_DIR / "koko_v100_live_value_loop.py"


def load_module(path: Path, name: str):
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_static_parameter_model_registry_loads_five_confirmed_coco_models():
    module = load_module(MODEL_PATH, "koko_parameter_models")

    models = module.list_parameter_models()
    ids = {item["model_id"] for item in models}

    assert ids == {"high_growth", "blue_ocean", "trend_new", "trend_growth", "stable_hot"}
    assert all(item["migration_status"] == "confirmed" for item in models)


def test_parameter_model_contract_retains_unsupported_filter_audit():
    module = load_module(MODEL_PATH, "koko_parameter_models")

    contract = module.parameter_model_contract("高增长模型")

    assert contract["status"] == "loaded"
    assert contract["model_id"] == "high_growth"
    assert contract["model_name"] == "高增长模型"
    assert contract["filters"]["child_sales_min"] == 300
    assert "child_sales_min" in contract["unsupported_filters"]
    assert "must not be silently dropped" in contract["unsupported_filters_policy"]


def test_live_source_task_includes_selected_parameter_model_from_scenario():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")

    task = module.source_task_from_runtime()

    assert task["model_id"] == "high_growth"
    assert task["selected_parameter_model"]["status"] == "loaded"
    assert task["selected_parameter_model"]["model_id"] == "high_growth"
    assert task["selected_parameter_model"]["unsupported_filter_count"] > 0


def test_live_source_task_can_select_model_by_runtime_model_id():
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    module.set_runtime_config({"task_model_id": "blue_ocean"})

    try:
        task = module.source_task_from_runtime()
    finally:
        module.set_runtime_config({})

    assert task["selected_parameter_model"]["status"] == "loaded"
    assert task["selected_parameter_model"]["model_id"] == "blue_ocean"
    assert task["selected_parameter_model"]["filters"]["monthly_sales_min"] == 300


def test_replay_enriches_legacy_source_task_with_selected_parameter_model(tmp_path):
    module = load_module(LIVE_PATH, "koko_v100_live_value_loop")
    module.MANUAL_1688_IMAGE_REVIEW_PATH = tmp_path / "empty_1688.json"
    module.COMPLIANCE_MANUAL_REVIEW_PATH = tmp_path / "empty_compliance.json"
    module.MANUAL_REVIEW_WORKLIST_PATH = tmp_path / "manual_review_worklist.json"
    module.MANUAL_1688_IMAGE_REVIEW_PATH.write_text('{"verdicts": []}', encoding="utf-8")
    module.COMPLIANCE_MANUAL_REVIEW_PATH.write_text('{"verdicts": []}', encoding="utf-8")

    replayed = module.replay_manual_review_result(
        {
            "source_task": {"model": "高增长模型"},
            "sources": [],
            "supplier_candidates": [],
            "decisions": [],
            "acceptance_field_matrix": [],
        }
    )

    assert replayed["source_task"]["model_id"] == "high_growth"
    assert replayed["source_task"]["selected_parameter_model"]["status"] == "loaded"
    assert replayed["source_task"]["selected_parameter_model"]["model_id"] == "high_growth"
