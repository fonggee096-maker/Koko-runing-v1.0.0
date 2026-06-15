from __future__ import annotations

import importlib.util
import json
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


def test_default_amazon_search_plan_is_multi_category_functional_keyword_pool():
    module = load_live_module()

    keywords = module.amazon_search_plan_keywords()

    assert "garden hose connector" in keywords
    assert "kitchen cabinet organizer" in keywords
    assert "running belt" in keywords
    assert len(keywords) >= 10


def test_search_prefilter_rejects_high_sales_old_generic_product():
    module = load_live_module()
    config = module.acceptance_scenario_prefilter_config()
    source = {
        "source_metrics": {
            "monthly_sales": 50000,
            "days_since_listing": 100,
            "variant_count": 20,
            "functional_use_case_status": "reject",
        }
    }

    passed, reasons = module.amazon_prefilter_for_acceptance_scenario(source, config)

    assert passed is False
    assert "aggregate_monthly_sales_too_high_before_child_sales" in reasons
    assert "listing_age_far_above_90_days" in reasons
    assert "variant_count_too_high_for_prefilter" in reasons
    assert "functional_profile_reject" in reasons


def test_search_prefilter_allows_plausible_functional_candidate():
    module = load_live_module()
    config = module.acceptance_scenario_prefilter_config()
    source = {
        "source_metrics": {
            "monthly_sales": 1800,
            "child_monthly_sales_midpoint": 1200,
            "days_since_listing": 45,
            "variant_count": 2,
            "functional_use_case_status": "pass",
        }
    }

    passed, reasons = module.amazon_prefilter_for_acceptance_scenario(source, config)

    assert passed is True
    assert reasons == []


def test_prefilter_defaults_are_derived_from_active_acceptance_scenario():
    module = load_live_module()

    config = module.acceptance_scenario_prefilter_config()

    assert config["scenario_id"] == "user_test_20260613_high_threshold_selection"
    assert config["child_monthly_sales_min"] == 600
    assert config["child_monthly_sales_max"] == 3000
    assert config["listing_age_prefilter_max_days"] == 90
    assert config["variant_count_prefilter_max"] == 3
    assert config["aggregate_monthly_sales_fallback_max"] == 12000


def test_prefilter_runtime_overrides_replace_scenario_thresholds():
    module = load_live_module()
    module.set_runtime_config(
        {
            "prefilter_child_sales_min": 100,
            "prefilter_child_sales_max": 500,
            "prefilter_listing_age_max_days": 180,
            "prefilter_variant_count_max": 5,
            "prefilter_aggregate_sales_max": 2000,
        }
    )

    try:
        config = module.acceptance_scenario_prefilter_config()
        source = {
            "source_metrics": {
                "monthly_sales": 1800,
                "child_monthly_sales_midpoint": 450,
                "days_since_listing": 120,
                "variant_count": 5,
                "functional_use_case_status": "pass",
            }
        }

        passed, reasons = module.amazon_prefilter_for_acceptance_scenario(source, config)

        assert passed is True
        assert reasons == []
        assert config["child_monthly_sales_min"] == 100
        assert config["child_monthly_sales_max"] == 500
        assert config["listing_age_prefilter_max_days"] == 180
        assert config["variant_count_prefilter_max"] == 5
    finally:
        module.set_runtime_config({})


def test_runtime_acceptance_scenario_replaces_default_manifest_and_prefilter(tmp_path):
    module = load_live_module()
    scenario_path = tmp_path / "custom_acceptance_scenario.json"
    scenario_path.write_text(
        json.dumps(
            {
                "scenario_id": "custom_user_profit_lightweight",
                "scenario_name": "custom user profit lightweight",
                "criteria": [
                    {
                        "id": "sales_window",
                        "type": "number_range",
                        "paths": ["source.source_metrics.child_monthly_sales_midpoint"],
                        "min": 100,
                        "max": 800,
                    },
                    {
                        "id": "new_listing_age",
                        "type": "days_since_date_max",
                        "days_paths": ["source.source_metrics.days_since_listing"],
                        "max_days": 180,
                    },
                    {
                        "id": "usable_function_profile",
                        "type": "enum_any",
                        "paths": ["source.source_metrics.functional_use_case_status"],
                        "allowed": ["pass", "review"],
                    },
                    {
                        "id": "variation_limit",
                        "type": "number_range",
                        "paths": ["source.source_metrics.variant_count"],
                        "max": 5,
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    module.set_runtime_config({"acceptance_scenario_paths": [str(scenario_path)]})

    try:
        result = module.default_result(runtime_config=module._runtime_config())
        config = module.acceptance_scenario_prefilter_config()

        assert result["active_acceptance_scenarios"][0]["scenario_id"] == "custom_user_profit_lightweight"
        assert config["scenario_id"] == "custom_user_profit_lightweight"
        assert config["child_monthly_sales_min"] == 100
        assert config["child_monthly_sales_max"] == 800
        assert config["listing_age_prefilter_max_days"] == 180
        assert config["variant_count_prefilter_max"] == 5
    finally:
        module.set_runtime_config({})


def test_prefilter_does_not_apply_default_thresholds_to_unrelated_scenario(tmp_path):
    module = load_live_module()
    scenario_path = tmp_path / "unrelated_acceptance_scenario.json"
    scenario_path.write_text(
        json.dumps(
            {
                "scenario_id": "brand_safety_only",
                "scenario_name": "brand safety only",
                "criteria": [
                    {
                        "id": "restricted_terms",
                        "type": "text_terms",
                        "paths": ["source.title"],
                        "exclude_any": ["toy", "medical"],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    module.set_runtime_config({"acceptance_scenario_paths": [str(scenario_path)]})

    try:
        config = module.acceptance_scenario_prefilter_config()
        source = {
            "source_metrics": {
                "monthly_sales": 50000,
                "days_since_listing": 1000,
                "variant_count": 99,
                "functional_use_case_status": "reject",
            }
        }

        passed, reasons = module.amazon_prefilter_for_acceptance_scenario(source, config)

        assert passed is True
        assert reasons == []
        assert config["child_monthly_sales_min"] is None
        assert config["child_monthly_sales_max"] is None
        assert config["aggregate_monthly_sales_fallback_max"] is None
        assert config["listing_age_prefilter_max_days"] is None
        assert config["variant_count_prefilter_max"] is None
        assert config["functional_profile_reject_skipped"] is False
    finally:
        module.set_runtime_config({})


def test_source_task_is_derived_from_active_scenario_task_profile():
    module = load_live_module()

    task = module.source_task_from_runtime()

    assert task["scenario_id"] == "user_test_20260613_high_threshold_selection"
    assert task["model_id"] == "high_growth"
    assert task["model"] == "高增长模型"
    assert task["category"] == "high-threshold functional product selection"
    assert task["target_count"] == 20
    assert "带电" in task["exclusions"]
    assert task["selected_parameter_model"]["model_id"] == "high_growth"


def test_source_task_can_change_with_runtime_scenario(tmp_path):
    module = load_live_module()
    scenario_path = tmp_path / "task_profile_scenario.json"
    scenario_path.write_text(
        json.dumps(
            {
                "scenario_id": "custom_task_profile",
                "scenario_name": "custom task profile",
                "task_profile": {
                    "model": "稳定利润模型",
                    "category": "kitchen storage",
                    "exclusions": ["glass", "electric"],
                    "target_count": 8,
                },
                "criteria": [
                    {
                        "id": "brand_safety",
                        "type": "text_terms",
                        "paths": ["source.title"],
                        "exclude_any": ["toy"],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    module.set_runtime_config({"acceptance_scenario_paths": [str(scenario_path)]})

    try:
        task = module.source_task_from_runtime()

        assert task["scenario_id"] == "custom_task_profile"
        assert task["model"] == "稳定利润模型"
        assert task["category"] == "kitchen storage"
        assert task["exclusions"] == ["glass", "electric"]
        assert task["target_count"] == 8
        assert task["selected_parameter_model"]["status"] == "missing"
    finally:
        module.set_runtime_config({})


def test_source_task_runtime_overrides_scenario_task_profile():
    module = load_live_module()
    module.set_runtime_config(
        {
            "task_model": "低竞争模型",
            "task_category": "pet grooming",
            "task_exclusions": ["battery", "liquid"],
            "task_target_count": 6,
        }
    )

    try:
        task = module.source_task_from_runtime()

        assert task["model"] == "低竞争模型"
        assert task["category"] == "pet grooming"
        assert task["exclusions"] == ["battery", "liquid"]
        assert task["target_count"] == 6
        assert task["selected_parameter_model"]["status"] == "missing"
    finally:
        module.set_runtime_config({})
