from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
LIVE_PATH = PACKAGE_DIR / "koko_v100_live_value_loop.py"


def load_live_module():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_v100_live_value_loop", LIVE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def source(source_id: str, category_leaf: str) -> dict:
    return {
        "source_product_id": source_id,
        "source_metrics": {"category_leaf": category_leaf},
    }


def test_task_level_acceptance_blocks_when_product_count_is_below_required_count():
    module = load_live_module()
    result = module.evaluate_task_level_acceptance(
        [source("B01", "Garden Hose Connectors"), source("B02", "Kitchen Storage Racks")],
        required_product_count=3,
        required_distinct_categories=3,
    )

    assert result["status"] == "blocked"
    assert result["actual_product_count"] == 2
    assert result["actual_distinct_categories"] == 2
    assert "required 3" in result["reason"]


def test_task_level_acceptance_rejects_duplicate_categories_even_when_count_is_met():
    module = load_live_module()
    result = module.evaluate_task_level_acceptance(
        [
            source("B01", "Garden Hose Connectors"),
            source("B02", "Garden Hose Connectors"),
            source("B03", "Kitchen Storage Racks"),
        ],
        required_product_count=3,
        required_distinct_categories=2,
        reject_duplicate_categories=True,
    )

    assert result["status"] == "reject"
    assert result["actual_product_count"] == 3
    assert result["actual_distinct_categories"] == 2
    assert result["duplicate_categories"]["garden hose connectors"] == ["B01", "B02"]


def test_task_level_acceptance_passes_required_distinct_categories():
    module = load_live_module()
    result = module.evaluate_task_level_acceptance(
        [
            source("B01", "Garden Hose Connectors"),
            source("B02", "Kitchen Storage Racks"),
            source("B03", "Bike Repair Tools"),
        ],
        required_product_count=3,
        required_distinct_categories=3,
    )

    assert result["status"] == "pass"
    assert result["reason"] == "task-level requirements are satisfied"


def test_task_level_requirements_are_derived_from_active_scenario():
    module = load_live_module()

    requirements = module.task_level_requirements_from_scenario()

    assert requirements["scenario_id"] == "user_test_20260613_high_threshold_selection"
    assert requirements["required_product_count"] == 20
    assert requirements["required_distinct_categories"] == 20
    assert requirements["reject_duplicate_categories"] is True


def test_task_level_acceptance_has_no_hidden_20_item_default():
    module = load_live_module()

    result = module.evaluate_task_level_acceptance(
        [source("B01", "Garden Hose Connectors")],
    )

    assert result["status"] == "pass"
    assert result["required_product_count"] == 0
    assert result["required_distinct_categories"] == 0
