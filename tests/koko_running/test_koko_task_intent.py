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


def test_custom_params_normalize_to_task_intent_contract():
    module = load_live_module()

    intent = module.normalize_custom_params(
        {
            "user_goal": "find kitchen storage products",
            "category": "kitchen storage",
            "keywords": "sink caddy, drawer organizer",
            "price_min": 8,
            "price_max": 25,
            "exclude_keywords": "glass,electric",
            "risk_exclusions": ["battery"],
            "min_margin": 0.35,
            "target_count": 10,
            "source_strategy": "amazon_listing_candidate",
            "allow_temu_reference": False,
        }
    )

    assert intent["schema_version"] == "koko_running.task_intent.v1"
    assert intent["keywords"] == ["sink caddy", "drawer organizer"]
    assert intent["price_range"] == {"min": 8, "max": 25, "currency": "USD"}
    assert intent["custom_filters"]["price_min"] == 8
    assert intent["custom_filters"]["margin_min"] == 0.35
    assert intent["allow_temu_reference"] is False


def test_search_strategy_merges_static_model_and_custom_overrides():
    module = load_live_module()
    module.set_runtime_config(
        {
            "custom_params": {
                "category": "kitchen storage",
                "keywords": ["sink caddy"],
                "price_min": 8,
                "price_max": 25,
                "min_margin": 0.35,
                "target_count": 10,
            }
        }
    )

    try:
        source_task = module.source_task_from_runtime()
        intent = module.task_intent_from_runtime(source_task)
        strategy = module.search_strategy_from_intent(intent)
    finally:
        module.set_runtime_config({})

    assert intent["category"] == "kitchen storage"
    assert intent["target_count"] == 10
    assert strategy["parameter_model_id"] == "high_growth"
    assert strategy["keywords"] == ["sink caddy"]
    assert strategy["merged_filters"]["child_sales_min"] == 300
    assert strategy["merged_filters"]["price_min"] == 8
    assert strategy["merged_filters"]["margin_min"] == 0.35
    assert "price_min" in strategy["unsupported_filters"]
    assert "child_sales_min" in strategy["unsupported_filters"]


def test_parse_runtime_args_accepts_custom_params_json_string():
    module = load_live_module()

    config = module.parse_runtime_args(
        [
            "--custom-params-json",
            '{"category":"pet grooming","keywords":["pet glove"],"target_count":5}',
        ]
    )

    assert config["custom_params"]["category"] == "pet grooming"
    assert config["custom_params"]["keywords"] == ["pet glove"]
    assert config["custom_params"]["target_count"] == 5
