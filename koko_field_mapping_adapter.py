"""Offline field mapping adapter for Koko Running v1.0.0.

This module intentionally contains no live API calls and reads no credentials.
It normalizes fixture-shaped records into the Koko dry-run contracts.
"""

from __future__ import annotations

from typing import Any


REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "amazon_source_product": (
        "source_product_id",
        "source_platform",
        "title",
        "image_url",
        "product_url",
        "price",
    ),
    "temu_reference_product": (
        "source_product_id",
        "source_platform",
        "title",
        "image_url",
        "product_url",
        "price",
    ),
    "aliprice_cross_validation": (
        "status",
        "source_platform",
        "listing_policy",
        "collection_target_platform",
        "amazon_candidate_id",
    ),
    "supplier_candidate": (
        "supplier_candidate_id",
        "supplier_platform",
        "title",
        "image_url",
        "product_url",
        "price",
    ),
    "dianxiaomi_queue_item": (
        "queue_id",
        "decision_id",
        "source_product_id",
        "source_platform",
        "supplier_candidate_id",
        "supplier_platform",
        "product_url",
        "pricing",
        "status",
        "dry_run",
    ),
}


ALIASES: dict[str, tuple[str, ...]] = {
    "source_product_id": ("source_product_id", "ProductId", "产品ASIN码", "asin", "product_id", "商品ID", "商品编号"),
    "supplier_candidate_id": ("supplier_candidate_id", "offer_id", "商品ID", "商品编号"),
    "source_platform": ("source_platform", "platform", "平台"),
    "title": ("title", "ProductName", "标题", "商品标题", "name", "product_title"),
    "image_url": ("image_url", "Photo", "mainImage", "main_image", "image", "图片", "主图"),
    "product_url": ("product_url", "url", "link", "商品链接", "链接"),
    "price": ("Price", "price", "价格", "amount"),
    "currency": ("currency", "币种"),
    "category": ("category", "类目", "分类"),
    "province": ("province", "省份", "发货省份"),
    "city": ("city", "城市", "发货城市"),
    "moq": ("moq", "起订量", "minimum_order_quantity"),
    "company_name": ("company_name", "供应商", "公司名称"),
    "shop_url": ("shop_url", "店铺链接"),
    "match_confidence": ("match_confidence", "confidence", "置信度"),
    "match_type": ("match_type", "匹配类型"),
    "variant_count": ("variant_count", "variation_count", "variants", "变体数", "子体数"),
    "seller_count": ("seller_count", "seller_num", "sellerCount", "卖家数", "卖家数量"),
    "days_since_listing": ("days_since_listing", "listed_days", "上架天数"),
    "temu_competition_count": ("temu_competition_count", "temu_same_count", "temu_exact_same_count", "Temu同款数"),
}

AMAZON_SOURCE_METRIC_FIELDS: dict[str, tuple[str, ...]] = {
    "asin": ("产品ASIN码", "asin", "source_product_id"),
    "parent_asin": ("父级ASIN码", "parent_asin"),
    "monthly_sales": ("月销量", "monthly_sales"),
    "monthly_revenue": ("月销额", "monthly_revenue"),
    "rating": ("星级", "rating"),
    "review_count": ("评论数", "review_count"),
    "fulfillment_method": ("发货方式", "fulfillment_method"),
    "fba_fee": ("FBA费用", "fba_fee"),
    "category_major": ("所属大类", "category_major"),
    "category_leaf": ("所属细分类目", "category_leaf"),
    "brand": ("品牌", "brand"),
    "weight": ("重量", "weight"),
    "package_size": ("包装尺寸", "package_size"),
    "has_aplus": ("APlus", "has_aplus"),
    "potential_index": ("产品潜力指数", "potential_index"),
    "seller_nationality": ("卖家国籍", "seller_nationality"),
    "listed_at": ("上架时间", "listed_at"),
    "days_since_listing": ("上架天数", "days_since_listing", "listed_days"),
    "variant_count": ("变体数", "子体数", "variant_count", "variation_count", "variants"),
    "seller_count": ("卖家数", "卖家数量", "seller_count", "seller_num", "sellerCount"),
    "temu_competition_count": ("Temu同款数", "temu_competition_count", "temu_same_count", "temu_exact_same_count"),
}

TEMU_TREND_METRIC_FIELDS: dict[str, tuple[str, ...]] = {
    "temu_product_id": ("ProductId", "source_product_id", "product_id"),
    "managed_type": ("ManagedType", "managed_type"),
    "monthly_sales": ("MonthlySaleCount", "monthly_sales"),
    "monthly_revenue": ("MonthlySaleAmount", "monthly_revenue"),
    "monthly_sales_growth": ("MonthlySaleCountGrowth", "monthly_sales_growth"),
    "cumulative_sales": ("CumulativeSaleCount", "cumulative_sales"),
    "rating": ("Star", "rating"),
    "review_count": ("ReviewCount", "review_count"),
    "sale_time": ("SaleTime", "sale_time"),
    "bsr_category": ("BsrCategory", "bsr_category"),
    "department": ("Department", "department"),
    "brand": ("BrandName", "brand"),
    "store_name": ("StoreName", "store_name"),
}


def _pick(raw: dict[str, Any], field: str, default: Any = None) -> Any:
    for key in ALIASES.get(field, (field,)):
        if key in raw and raw[key] not in (None, ""):
            return raw[key]
    return default


def _pick_from_keys(raw: dict[str, Any], keys: tuple[str, ...], default: Any = None) -> Any:
    for key in keys:
        if key in raw and raw[key] is not None:
            return raw[key]
    return default


def _mapped_fields(raw: dict[str, Any], field_map: dict[str, tuple[str, ...]]) -> dict[str, Any]:
    return {
        normalized_key: _pick_from_keys(raw, raw_keys)
        for normalized_key, raw_keys in field_map.items()
        if _pick_from_keys(raw, raw_keys) is not None
    }


def _price_value(value: Any) -> Any:
    if isinstance(value, dict):
        amount = value.get("amount")
        currency = value.get("currency")
        if currency:
            return {"amount": amount, "currency": currency}
        return amount
    return value


def validate_required_fields(record: dict[str, Any], contract_name: str) -> dict[str, Any]:
    """Validate a normalized record and raise ValueError with structured detail."""
    required = REQUIRED_FIELDS.get(contract_name)
    if required is None:
        raise ValueError(
            {
                "error": "unknown_contract",
                "contract_name": contract_name,
                "known_contracts": sorted(REQUIRED_FIELDS),
            }
        )
    missing = [field for field in required if record.get(field) in (None, "", [])]
    if missing:
        raise ValueError(
            {
                "error": "missing_required_fields",
                "contract_name": contract_name,
                "missing_fields": missing,
            }
        )
    return record


def normalize_amazon_source(raw: dict[str, Any]) -> dict[str, Any]:
    source_metrics = _mapped_fields(raw, AMAZON_SOURCE_METRIC_FIELDS)
    record = {
        "source_product_id": _pick(raw, "source_product_id"),
        "source_platform": "amazon",
        "source_role": "listing_candidate",
        "listing_policy": "listing_candidate",
        "collection_eligibility": "eligible",
        "listing_allowed": True,
        "title": _pick(raw, "title"),
        "image_url": _pick(raw, "image_url"),
        "product_url": _pick(raw, "product_url"),
        "price": _price_value(_pick(raw, "price")),
        "category": _pick(raw, "category") or source_metrics.get("category_leaf") or source_metrics.get("category_major"),
        "source_metrics": source_metrics,
        "evidence": raw.get("evidence", {"source": "fixture", "mode": "offline"}),
    }
    return validate_required_fields(record, "amazon_source_product")


def normalize_temu_reference(raw: dict[str, Any]) -> dict[str, Any]:
    trend_metrics = _mapped_fields(raw, TEMU_TREND_METRIC_FIELDS)
    record = {
        "source_product_id": _pick(raw, "source_product_id"),
        "source_platform": "temu",
        "source_role": "trend_reference",
        "listing_policy": "reference_only",
        "collection_eligibility": "not_eligible",
        "listing_allowed": False,
        "title": _pick(raw, "title"),
        "image_url": _pick(raw, "image_url"),
        "product_url": _pick(raw, "product_url"),
        "price": _price_value(_pick(raw, "price")),
        "category": _pick(raw, "category"),
        "trend_metrics": trend_metrics,
        "days_since_listing": raw.get("days_since_listing", raw.get("上架天数")),
        "shop_type": raw.get("shop_type", raw.get("店铺类型")),
        "weekly_sales": raw.get("weekly_sales", raw.get("周销量")),
        "total_sales": raw.get("total_sales", raw.get("总销量")),
        "qualification_flags": raw.get("qualification_flags", {}),
        "evidence": raw.get("evidence", {"source": "fixture", "mode": "offline"}),
    }
    return validate_required_fields(record, "temu_reference_product")


def normalize_aliprice_reverse_lookup(raw: dict[str, Any]) -> dict[str, Any]:
    match = raw.get("amazon_exact_match") or raw.get("amazon_match") or {}
    amazon_candidate_id = _pick(match, "source_product_id", "") if match else ""
    status = "matched" if amazon_candidate_id else "blocked"
    record = {
        "status": raw.get("status", status),
        "source_platform": "temu",
        "listing_policy": "reference_only",
        "collection_target_platform": "amazon" if amazon_candidate_id else "",
        "amazon_candidate_id": amazon_candidate_id,
        "match_type": _pick(match, "match_type"),
        "match_confidence": _pick(match, "match_confidence"),
        "live_network_called": bool(raw.get("live_network_called", False)),
        "temu_listing_allowed": False,
    }
    return validate_required_fields(record, "aliprice_cross_validation")


def normalize_1688_supplier_candidate(raw: dict[str, Any]) -> dict[str, Any]:
    record = {
        "supplier_candidate_id": _pick(raw, "supplier_candidate_id"),
        "supplier_platform": "1688",
        "title": _pick(raw, "title"),
        "image_url": _pick(raw, "image_url"),
        "product_url": _pick(raw, "product_url"),
        "price": _price_value(_pick(raw, "price")),
        "moq": _pick(raw, "moq"),
        "province": _pick(raw, "province"),
        "city": _pick(raw, "city"),
        "company_name": _pick(raw, "company_name"),
        "shop_url": _pick(raw, "shop_url"),
        "evidence_source": raw.get("evidence_source", "1688_image_search_fixture"),
    }
    return validate_required_fields(record, "supplier_candidate")


def build_dianxiaomi_queue_item(decision: dict[str, Any], supplier: dict[str, Any]) -> dict[str, Any]:
    if decision.get("source_platform") != "amazon":
        raise ValueError(
            {
                "error": "queue_rejected",
                "reason": "Only Amazon listing candidates can enter Dianxiaomi dry-run queue.",
                "source_platform": decision.get("source_platform"),
            }
        )
    if decision.get("decision") != "pass":
        raise ValueError({"error": "queue_rejected", "reason": "Decision is not pass."})
    if decision.get("listing_policy") != "listing_candidate" or decision.get("listing_allowed") is not True:
        raise ValueError({"error": "queue_rejected", "reason": "Source is not an eligible listing candidate."})
    if decision.get("collection_eligibility") != "eligible":
        raise ValueError({"error": "queue_rejected", "reason": "Collection eligibility is not eligible."})
    if not decision.get("pricing"):
        raise ValueError({"error": "queue_rejected", "reason": "Pricing is missing."})
    normalized_supplier = normalize_1688_supplier_candidate(supplier)
    record = {
        "queue_id": f"dxm-{decision['decision_id']}",
        "decision_id": decision["decision_id"],
        "source_product_id": decision["source_product_id"],
        "source_platform": "amazon",
        "supplier_candidate_id": normalized_supplier["supplier_candidate_id"],
        "supplier_platform": normalized_supplier["supplier_platform"],
        "product_url": normalized_supplier["product_url"],
        "pricing": decision["pricing"],
        "status": "queued",
        "dry_run": True,
        "requires_user_confirmation": True,
    }
    return validate_required_fields(record, "dianxiaomi_queue_item")
