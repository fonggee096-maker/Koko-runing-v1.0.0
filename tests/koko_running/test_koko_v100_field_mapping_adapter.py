from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
ADAPTER_PATH = PACKAGE_DIR / "koko_field_mapping_adapter.py"
DRY_RUN_PATH = PACKAGE_DIR / "koko_v100_value_loop_dry_run.py"
FIXTURE_PATH = PACKAGE_DIR / "fixtures" / "field_mapping_samples.json"


def load_module(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def samples() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_amazon_english_fields_normalize_to_listing_candidate():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    record = adapter.normalize_amazon_source(samples()["amazon_raw_english"])
    assert record["source_product_id"] == "amazon-run-v100-001"
    assert record["source_platform"] == "amazon"
    assert record["source_role"] == "listing_candidate"
    assert record["listing_policy"] == "listing_candidate"
    assert record["collection_eligibility"] == "eligible"
    assert record["listing_allowed"] is True
    assert record["image_url"].endswith("amazon-running-belt.jpg")


def test_amazon_chinese_fields_normalize_to_same_standard_fields():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    english = adapter.normalize_amazon_source(samples()["amazon_raw_english"])
    chinese = adapter.normalize_amazon_source(samples()["amazon_raw_chinese_keys"])
    for field in ["source_product_id", "source_platform", "title", "image_url", "product_url", "price"]:
        assert chinese[field] == english[field]
    assert chinese["listing_policy"] == "listing_candidate"


def test_amazon_live_chinese_fields_map_to_source_metrics_with_numeric_types():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    sample = samples()["amazon_raw_chinese_keys"]
    raw = {
        key: sample[key]
        for key in [
            "产品ASIN码",
            "父级ASIN码",
            "主图",
            "标题",
            "价格",
            "月销量",
            "月销额",
            "星级",
            "评论数",
            "发货方式",
            "FBA费用",
            "所属大类",
            "所属细分类目",
            "品牌",
            "重量",
            "包装尺寸",
            "APlus",
            "产品潜力指数",
            "卖家国籍",
            "上架时间",
        ]
    }
    raw["商品链接"] = sample["商品链接"]
    record = adapter.normalize_amazon_source(raw)
    metrics = record["source_metrics"]
    assert record["source_product_id"] == "amazon-run-v100-001"
    assert metrics["asin"] == "amazon-run-v100-001"
    assert metrics["parent_asin"] == "amazon-run-v100-parent"
    assert metrics["monthly_sales"] == 55650
    assert metrics["monthly_revenue"] == 1612180.5
    assert metrics["rating"] == 4.6
    assert metrics["review_count"] == 16198
    assert metrics["fulfillment_method"] == "FBA"
    assert metrics["fba_fee"] == 7.18
    assert metrics["category_major"] == "Sports & Outdoors"
    assert metrics["category_leaf"] == "Running Gear"
    assert metrics["brand"] == "Koko Fixture Brand"
    assert metrics["weight"] == 0.45
    assert metrics["package_size"] == 12
    assert metrics["has_aplus"] is True
    assert metrics["potential_index"] == 82.0
    assert metrics["seller_nationality"] == "US"
    assert metrics["listed_at"] == "2024-01-15"
    assert isinstance(metrics["monthly_sales"], int)
    assert isinstance(metrics["monthly_revenue"], float)
    assert isinstance(metrics["rating"], float)
    assert isinstance(metrics["review_count"], int)


def test_temu_normalize_is_reference_only_not_eligible_and_not_allowed():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    record = adapter.normalize_temu_reference(samples()["temu_raw_reference"])
    assert record["source_platform"] == "temu"
    assert record["source_role"] == "trend_reference"
    assert record["listing_policy"] == "reference_only"
    assert record["collection_eligibility"] == "not_eligible"
    assert record["listing_allowed"] is False


def test_temu_live_english_fields_map_to_trend_metrics_and_remain_not_eligible():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    sample = samples()["temu_raw_reference"]
    raw = {
        key: sample[key]
        for key in [
            "ProductId",
            "ProductName",
            "Photo",
            "Price",
            "ManagedType",
            "MonthlySaleCount",
            "MonthlySaleAmount",
            "MonthlySaleCountGrowth",
            "CumulativeSaleCount",
            "Star",
            "ReviewCount",
            "SaleTime",
            "BsrCategory",
            "Department",
            "BrandName",
            "StoreName",
        ]
    }
    raw["product_url"] = sample["product_url"]
    record = adapter.normalize_temu_reference(raw)
    metrics = record["trend_metrics"]
    assert record["source_product_id"] == "temu-run-v100-001"
    assert record["source_platform"] == "temu"
    assert record["listing_policy"] == "reference_only"
    assert record["collection_eligibility"] == "not_eligible"
    assert record["listing_allowed"] is False
    assert metrics["temu_product_id"] == "temu-run-v100-001"
    assert metrics["managed_type"] == "半托管"
    assert metrics["monthly_sales"] == 12728
    assert metrics["monthly_revenue"] == 21764.88
    assert metrics["monthly_sales_growth"] == 0.0
    assert metrics["cumulative_sales"] == 81000
    assert metrics["rating"] == 4.7
    assert metrics["review_count"] == 163
    assert metrics["sale_time"] == "2025-10-01"
    assert metrics["bsr_category"][0]["Name"] == "Running Belts"
    assert metrics["department"]["Name"] == "Sports & Outdoors"
    assert metrics["brand"] == "SUOSDEY"
    assert metrics["store_name"] == ""
    assert isinstance(metrics["monthly_sales"], int)
    assert isinstance(metrics["monthly_revenue"], float)
    assert isinstance(metrics["monthly_sales_growth"], float)
    assert isinstance(metrics["review_count"], int)


def test_aliprice_reverse_lookup_only_produces_amazon_cross_validation():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    record = adapter.normalize_aliprice_reverse_lookup(samples()["aliprice_reverse_lookup_match"])
    assert record["status"] == "matched"
    assert record["source_platform"] == "temu"
    assert record["listing_policy"] == "reference_only"
    assert record["temu_listing_allowed"] is False
    assert record["collection_target_platform"] == "amazon"
    assert record["amazon_candidate_id"] == "amazon-run-v100-001"


def test_1688_supplier_candidate_standardizes_price_url_and_province():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    record = adapter.normalize_1688_supplier_candidate(samples()["supplier_1688_raw"])
    assert record["supplier_candidate_id"] == "1688-koko-run-v100-001"
    assert record["supplier_platform"] == "1688"
    assert record["product_url"] == "https://detail.1688.com/offer/1688-koko-run-v100-001.html"
    assert record["price"] == 20
    assert record["province"] == "广东"


def test_missing_required_field_fails_with_structured_error():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    with pytest.raises(ValueError) as exc:
        adapter.normalize_amazon_source(samples()["invalid_missing_required_field"])
    error = exc.value.args[0]
    assert error["error"] == "missing_required_fields"
    assert error["contract_name"] == "amazon_source_product"
    assert {"source_product_id", "image_url", "product_url"} <= set(error["missing_fields"])


def test_build_dianxiaomi_queue_item_rejects_temu():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    supplier = adapter.normalize_1688_supplier_candidate(samples()["supplier_1688_raw"])
    decision = {
        "decision_id": "decision-temu-run-v100-001",
        "source_product_id": "temu-run-v100-001",
        "source_platform": "temu",
        "listing_policy": "reference_only",
        "listing_allowed": False,
        "collection_eligibility": "not_eligible",
        "decision": "pass",
        "pricing": {"supplier_price": 20, "suggested_price_min": 50, "suggested_price_max": 60},
    }
    with pytest.raises(ValueError) as exc:
        adapter.build_dianxiaomi_queue_item(decision, supplier)
    assert "Only Amazon" in exc.value.args[0]["reason"]


def test_build_dianxiaomi_queue_item_accepts_amazon_pass_eligible_pricing_and_supplier():
    adapter = load_module(ADAPTER_PATH, "koko_field_mapping_adapter")
    dry_run = load_module(DRY_RUN_PATH, "koko_v100_value_loop_dry_run")
    supplier = adapter.normalize_1688_supplier_candidate(samples()["supplier_1688_raw"])
    decision = {
        "decision_id": "decision-amazon-run-v100-001",
        "source_product_id": "amazon-run-v100-001",
        "source_platform": "amazon",
        "listing_policy": "listing_candidate",
        "listing_allowed": True,
        "collection_eligibility": "eligible",
        "decision": "pass",
        "pricing": dry_run.calculate_pricing(supplier["price"]),
    }
    item = adapter.build_dianxiaomi_queue_item(decision, supplier)
    assert item["source_platform"] == "amazon"
    assert item["supplier_platform"] == "1688"
    assert item["status"] == "queued"
    assert item["dry_run"] is True
    assert item["pricing"]["suggested_price_min"] == 50
    assert item["pricing"]["suggested_price_max"] == 60
