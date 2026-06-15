# Koko Running v1.0.0 Field Mapping Contract

Scope: offline schema stabilization only. This contract does not authorize live Sorftime, Amazon, Temu, Aliprice, 1688, or Dianxiaomi calls, and it must not contain credentials, cookies, shop IDs, or account data.

Status labels:

- `required`: Koko dry-run cannot continue without this field.
- `optional`: Koko can preserve or display the field, but it is not required for the current dry-run gate.
- `verified_live_shape`: the adapter maps a field from the single-sample live shape captured in the v1.0.0 probe artifacts.
- `pending_mapping`: the field likely exists in a live provider response or downstream API, but the exact live key or semantics are not verified in this offline package.

## Amazon Source Product

Amazon Sorftime or platform raw fields normalize to Koko `source_product`. Amazon is the only platform that can become `listing_candidate` in v1.0.0.

| Raw field aliases | Koko standard field | Status | Notes |
|---|---|---|---|
| `asin`, `product_id`, `商品ID`, `商品编号` | `source_product_id` | required | Offline fixture ID or ASIN-shaped source identifier. |
| `platform`, `平台` | `source_platform` | required | Adapter sets `amazon`. |
| derived | `source_role` | required | Adapter sets `listing_candidate`. |
| derived | `listing_policy` | required | Adapter sets `listing_candidate`. |
| derived | `collection_eligibility` | required | Adapter sets `eligible` before later risk/exact-match gates. |
| derived | `listing_allowed` | required | Adapter sets `true`. |
| `title`, `标题`, `商品标题`, `name`, `product_title` | `title` | required | Used by risk scan and same-product gate. |
| `image_url`, `mainImage`, `main_image`, `image`, `图片`, `主图` | `image_url` | required | Used for 1688 image-search candidate recall. |
| `product_url`, `url`, `link`, `商品链接`, `链接` | `product_url` | required | Source evidence link. |
| `price`, `价格`, `amount` | `price` | required | May be numeric or `{amount,currency}`. |
| `category`, `类目`, `分类` | `category` | optional | Preserved for downstream review. |
| `产品ASIN码`, `父级ASIN码`, `月销量`, `月销额`, `星级`, `评论数`, `发货方式`, `FBA费用`, `所属大类`, `所属细分类目`, `品牌`, `重量`, `包装尺寸`, `APlus`, `产品潜力指数`, `卖家国籍`, `上架时间` | `source_metrics` | verified_live_shape | Mapped from the Amazon Sorftime single-sample live shape. `产品ASIN码` also maps to `source_product_id` and `source_metrics.asin`. |

## Temu Reference Product

Temu Sorftime or platform raw fields normalize to Koko `reference_product`. Temu is trend/reference evidence only and never enters Dianxiaomi queue in v1.0.0.

| Raw field aliases | Koko standard field | Status | Notes |
|---|---|---|---|
| `product_id`, `商品ID`, `商品编号` | `source_product_id` | required | Offline fixture source identifier. |
| `platform`, `平台` | `source_platform` | required | Adapter sets `temu`. |
| derived | `source_role` | required | Adapter sets `trend_reference`. |
| derived | `listing_policy` | required | Adapter sets `reference_only`. |
| derived | `collection_eligibility` | required | Adapter sets `not_eligible`. |
| derived | `listing_allowed` | required | Adapter sets `false`. |
| `title`, `标题`, `商品标题`, `name`, `product_title` | `title` | required | Used for trend review only. |
| `image_url`, `mainImage`, `main_image`, `image`, `图片`, `主图` | `image_url` | required | Used as reference evidence only. |
| `product_url`, `url`, `link`, `商品链接`, `链接` | `product_url` | required | Reference evidence link. |
| `price`, `价格`, `amount` | `price` | required | Reference price only; not queue pricing. |
| `category`, `类目`, `分类` | `category` | optional | Preserved for review. |
| `days_since_listing`, `上架天数` | `days_since_listing` | optional | Used by current offline Temu filter when present. |
| `shop_type`, `店铺类型` | `shop_type` | optional | Used by current offline Temu filter when present. |
| `weekly_sales`, `周销量` | `weekly_sales` | optional | Used by current offline Temu filter when present. |
| `total_sales`, `总销量` | `total_sales` | optional | Used by current offline Temu filter when present. |
| `qualification_flags` | `qualification_flags` | optional | Risk/function flags used by current offline filter. |
| `ProductId`, `ManagedType`, `MonthlySaleCount`, `MonthlySaleAmount`, `MonthlySaleCountGrowth`, `CumulativeSaleCount`, `Star`, `ReviewCount`, `SaleTime`, `BsrCategory`, `Department`, `BrandName`, `StoreName` | `trend_metrics` | verified_live_shape | Mapped from the Temu Sorftime single-sample live shape. `ProductId` also maps to `source_product_id` and `trend_metrics.temu_product_id`; Temu remains reference-only and never enters queue. |

## Decision Scoring Inputs and Gates

The dry-run decision layer must consume mapped metrics, not just preserve them. `source_metrics` and `trend_metrics` are scoring inputs for offline operating judgment only; they do not authorize live collection by themselves.

### Amazon listing candidate scoring

Amazon decisions use `source_metrics` plus normalized `price`. Required scoring input metrics are:

- `monthly_sales`
- `monthly_revenue`
- `rating`
- `review_count`
- `fulfillment_method`
- `fba_fee`
- `category_major`
- `category_leaf`
- `price`
- `has_aplus`
- `potential_index`

The decision output contract must include:

- `decision`
- `score`
- `score_breakdown`
- `scoring_input_metrics`
- `risk_flags`
- `reasons`
- `operational_judgment`
- `queue_eligible`

Amazon can become `decision=pass` only when all gates are true:

- `source_platform=amazon`
- `listing_policy=listing_candidate`
- `listing_allowed=true`
- `collection_eligibility=eligible`
- supplier candidate is attached
- pricing output exists
- `exact_same_product_gate=pass`
- title risk scan has no high-risk match
- decision score is at or above pass threshold
- metric risk flags do not exceed the auto-pass line

Only `pass` plus `eligible` plus `listing_allowed=true` plus supplier plus pricing plus `exact_same_product_gate=pass` can enter the dry-run queue. If score is weak, risk flags are material, or exact-match evidence is incomplete, the item must be `review` or `reject` and cannot enter the dry-run queue.

### Exact same-product gate contract

The exact same-product gate is an offline identity gate between the Amazon source product and a 1688 supplier candidate. Same product type != exact same product: a waterproof phone pouch, a running phone holder, a waist belt, an armband, or another item with the same use case may still be a different SKU and must not be promoted to `pass` without exact identity evidence.

Gate output must include:

- `gate_status`: `pass`, `review`, or `reject` for Amazon candidates; `not_applicable` for Temu references.
- `exact_match`: boolean; only `true` when every required identity check passes.
- `confidence` or `score`: offline evidence score from the identity checks.
- `identity_checks`: structured per-field evidence with source value, supplier value, and field status.
- `mismatch_reasons`: operator-readable conflicts.
- `decision_effect`: `pass_allowed`, `review_required`, `reject_required`, or `reference_only`.

Required identity checks:

- pack/count/bundle composition
- color combination
- shape/silhouette/structure
- closure/opening mechanism
- accessories/straps/components
- phone-window/layout/geometry or the equivalent category-defining structure field
- brand/logo/IP risk when visible in fixture text

Decision binding:

- Amazon can become `decision=pass` and `queue_eligible=true` only when `exact_same_product_gate.gate_status=pass`, `exact_same_product_gate.exact_match=true`, and the existing score/risk/pricing gates also pass.
- `gate_status=review` forces `decision=review`, `collection_eligibility=needs_review`, and `queue_eligible=false`, even when sales, score, or revenue are high.
- `gate_status=reject` forces `decision=reject`, `collection_eligibility=not_eligible`, and `queue_eligible=false`, even when sales, score, or revenue are high.
- User-reviewed B0BTJ68LSC-style waterproof phone pouch 1688 candidates are same-use-case evidence only and must remain `review` or `reject`; they cannot become `pass` in v1.0.0.
- Temu remains `decision=reference_only`, `listing_policy=reference_only`, `listing_allowed=false`, `collection_eligibility=not_eligible`, and `queue_eligible=false`; exact gate evidence must not convert Temu into a queue item.

### Visual Evidence / Contact Sheet Contract

The visual evidence layer is an offline audit contract attached to exact same-product decisions. It is narrow evidence for human review and queue gating; it does not fetch, scrape, or validate live Amazon, Temu, Sorftime, 1688, Aliprice, or Dianxiaomi images.

Each Amazon-to-1688 exact gate decision must include `visual_evidence` or `contact_sheet_evidence` with:

- `source_image_ref`: local fixture placeholder reference for the Amazon/source image evidence.
- `supplier_image_ref`: local fixture placeholder reference for the 1688/supplier image evidence.
- `contact_sheet_path`: local artifact path under `docs/koko-running/v1.0.0-product-package/out/contact_sheets/`.
- `visual_checks`: structured checks for visible identity traits such as pack/count, silhouette, closure, components, and phone-window layout.
- `visual_mismatch_reasons`: operator-readable visual conflicts. Positive samples may use an empty list.
- `visual_gate_status`: `pass`, `review`, or `reject` for Amazon candidates; `reference_only` or `not_applicable` for Temu references.

Path and no-live requirements:

- `contact_sheet_path` must point to a generated local `.svg`, `.html`, or `.png` file.
- Contact sheets must be readable without network access and must not depend on remote image URLs for acceptance.
- Placeholder graphics/text are allowed when no real local image exists, provided the artifact clearly shows source vs supplier, sample id, gate status, and key conflicts.
- Contact sheets are offline audit evidence only. They do not mean live image crawl, live image search, live collection, import, or publish has completed.

Queue gate impact:

- Amazon can enter the dry-run Dianxiaomi queue only when `exact_same_product_gate.gate_status=pass`, `exact_same_product_gate.exact_match=true`, and `visual_evidence.visual_gate_status=pass`, in addition to score, risk, pricing, and listing-policy gates.
- `visual_gate_status=review` or `visual_gate_status=reject` keeps `queue_eligible=false`.
- A contact sheet file is never sufficient to promote a same-use-case or same-category candidate to pass.
- User-reviewed 673765443659 / B0BTJ68LSC-style same-use-case candidates must remain `reject` or `review` and cannot enter the queue.
- Temu visual evidence is `reference_only` or `not_applicable` and never creates queue eligibility.

### Temu trend reference scoring

Temu decisions use `trend_metrics` plus normalized `price`. Required scoring input metrics are:

- `monthly_sales`
- `monthly_revenue`
- `monthly_sales_growth`
- `cumulative_sales`
- `managed_type`
- `rating`
- `review_count`
- `bsr_category`
- `department`
- `price`

Temu may receive a high trend score, but the decision remains operationally reference-only:

- `decision=reference_only`
- `listing_policy=reference_only`
- `listing_allowed=false`
- `collection_eligibility=not_eligible`
- `queue_eligible=false`
- no Dianxiaomi queue item may be created from the Temu source

The readable report must translate decisions into operating language: recommended collection, reference only, human review, or abandon with reasons.

## Aliprice Reverse Lookup Cross Validation

Aliprice reverse lookup output only creates Amazon cross-validation evidence. It does not convert Temu into a collection target.

| Raw field aliases | Koko standard field | Status | Notes |
|---|---|---|---|
| derived from lookup result | `status` | required | `matched` when an Amazon candidate is present, otherwise `blocked`. |
| `source_platform` | `source_platform` | required | Adapter sets `temu` for this cross-check path. |
| derived | `listing_policy` | required | Adapter sets `reference_only`. |
| derived | `collection_target_platform` | required | `amazon` only when Amazon match exists. |
| `amazon_exact_match.asin`, `amazon_exact_match.source_product_id` | `amazon_candidate_id` | required | Candidate used for Amazon-side collection validation. |
| `amazon_exact_match.match_type`, `匹配类型` | `match_type` | optional | Preserved as evidence. |
| `amazon_exact_match.match_confidence`, `confidence`, `置信度` | `match_confidence` | optional | Preserved as evidence. |
| live provider request/response IDs | `provider_trace` | pending_mapping | Not verified offline. |

## 1688 Supplier Candidate

1688 direct image-search crawler output normalizes to Koko `supplier_candidate`.

| Raw field aliases | Koko standard field | Status | Notes |
|---|---|---|---|
| `offer_id`, `supplier_candidate_id`, `商品ID`, `商品编号` | `supplier_candidate_id` | required | Offline 1688 offer fixture ID. |
| derived | `supplier_platform` | required | Adapter sets `1688`. |
| `title`, `标题`, `商品标题`, `name`, `product_title` | `title` | required | Used by same-product gate. |
| `image_url`, `mainImage`, `main_image`, `image`, `图片`, `主图` | `image_url` | required | Supplier evidence image. |
| `product_url`, `url`, `link`, `商品链接`, `链接` | `product_url` | required | Supplier offer evidence link. |
| `price`, `价格`, `amount` | `price` | required | Supplier base price; current rule maps `20` to `50-60`. |
| `moq`, `起订量`, `minimum_order_quantity` | `moq` | optional | Preserved for sourcing review. |
| `province`, `省份`, `发货省份` | `province` | optional | Fixture uses `广东`. |
| `city`, `城市`, `发货城市` | `city` | optional | Fixture uses `深圳`. |
| `company_name`, `供应商`, `公司名称` | `company_name` | optional | Fixture-only supplier name, no real account data. |
| `shop_url`, `店铺链接` | `shop_url` | optional | Fixture evidence URL. |
| live crawler search ranking metadata | `search_trace` | pending_mapping | Direct crawler result shape is normalized before Koko decision logic. |

## Acceptance Gates

Koko acceptance gates are scenario-level validation contracts. They are not hardcoded to a single user's task.

The generic evaluator is:

- `koko_acceptance_gate.evaluate_acceptance_gate`
- `koko_acceptance_gate.load_acceptance_scenario`

Each scenario defines its own criteria list. Criteria can read normalized `source`, `supplier`, `decision`, and external `context` fields. Supported criterion families include:

- numeric ranges such as sales, price, seller count, variant count, and competition count
- listing age windows from either `days_since_listing` or `listed_at`
- allowed enum values such as fulfillment mode
- include/exclude text terms for category, function, and risk filters
- supplier presence and exact same-product gate status
- estimated supplier-cost margin
- manual or visual review requirements

The 2026-06-13 high-threshold user test is represented as preset `USER_TEST_20260613_SCENARIO`. It includes monthly sales 600-3000, listing age <=90 days, variant count <=3, Temu competition <=2, seller count >=2, 1688 same-product evidence, profit opportunity, functional/non-aesthetic product checks, and manual visual review for logo/patent risk.

This preset is also stored as a runtime config:

- `acceptance_scenarios/user_test_20260613_high_threshold_selection.json`

This preset is only one scenario. Other users can define different acceptance fields and thresholds without changing the core decision engine. Runtime scripts evaluate the configured `ACTIVE_ACCEPTANCE_SCENARIOS` list and attach every scenario result to the decision.

Acceptance gate output is attached to decisions under:

```json
{
  "acceptance_gates": {
    "scenario_id": {
      "status": "pass | review | reject | blocked",
      "criteria": {},
      "summary": {}
    }
  }
}
```

Missing hard evidence should normally produce `review`, not `pass`. Missing supplier evidence can produce `blocked`. The report layer must show these gate reasons in operating language instead of asking users to inspect raw JSON.

## Dianxiaomi Dry-Run Queue Item

Koko `decision` plus `supplier_candidate` builds a Dianxiaomi dry-run queue item only when the source is Amazon, decision is `pass`, collection is `eligible`, listing is allowed, supplier exists, and pricing exists.

| Input source | Koko queue field | Status | Notes |
|---|---|---|---|
| `decision.decision_id` | `decision_id` | required | Links queue item to decision. |
| derived | `queue_id` | required | Offline dry-run ID, not a real Dianxiaomi ID. |
| `decision.source_product_id` | `source_product_id` | required | Must be Amazon source. |
| `decision.source_platform` | `source_platform` | required | Must be `amazon`. |
| `supplier.supplier_candidate_id` | `supplier_candidate_id` | required | Must reference normalized 1688 supplier. |
| `supplier.supplier_platform` | `supplier_platform` | required | Must be `1688`. |
| `supplier.product_url` | `product_url` | required | Supplier offer URL for dry-run evidence. |
| `decision.pricing` | `pricing` | required | Must include supplier price and suggested range. |
| derived | `status` | required | Adapter sets `queued`. |
| derived | `dry_run` | required | Adapter sets `true`. |
| derived | `requires_user_confirmation` | optional | Adapter sets `true`; no live collection occurs. |
| Dianxiaomi live field names | `dianxiaomi_payload` | pending_mapping | Real queue/import schema is not verified and must be checked before narrow live. |

## Residual Pending Mapping

There are residual `pending_mapping` items for Aliprice provider trace fields, direct 1688 crawler ranking metadata, and Dianxiaomi import/queue payload fields. These are intentionally not guessed in this offline layer.

## Offline package evidence notes

This versioned package is self-contained for dry-run/offline-fixture validation only. It does not depend on live schema probe artifacts being committed with the user delivery package.

- Amazon source metrics are represented by the local fixture fields consumed by `koko_field_mapping_adapter.py` and `koko_v100_value_loop_dry_run.py`.
- Temu trend metrics are represented by local fixture fields and remain `reference_only`, `not_eligible`, `listing_allowed=false`, and never enter the Dianxiaomi queue.
- Aliprice reverse lookup provider trace remains `pending_mapping`; this package does not claim a live Aliprice lookup.
- 1688 supplier candidates are local dry-run supplier fixtures; no new live 1688/browser probe is part of this package.
- Dianxiaomi output is only a local dry-run queue schema; no real collection, import, publish, account, or store action is executed.

Pending mapping count is 3 in this contract: Aliprice `provider_trace`, 1688 `search_trace`, and Dianxiaomi `dianxiaomi_payload` remain pending.
