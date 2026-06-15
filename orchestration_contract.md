# Orchestration Contract

Status: v1.0.0 function-addition contract, offline only.

## Flow

1. Sorftime MCP provides Amazon product-selection evidence and Temu trend-reference evidence.
2. Amazon results are normalized as listing candidates.
3. Temu results are normalized as `reference_only` and `not_eligible`.
4. Temu references may be passed through Aliprice image reverse lookup to find an Amazon same-product fixture.
5. The collection object is the Amazon candidate, never the Temu product.
6. Koko-owned direct `ali1688_image_search_crawler_direct.search_1688_by_image_impl` recalls 1688 same-product supplier candidates.
7. The virtualized skill layer runs risk exclusion, exact same-product gate, and pricing recommendation.
8. Dianxiaomi dry-run queue accepts only Amazon + `pass` + `eligible` + exact gate pass + pricing output.

## Boundaries

Temu is cross-validation evidence only. It remains `source_platform=temu`, `listing_policy=reference_only`, and `collection_eligibility=not_eligible`.

1688 image recall is Koko-owned MCP capability. It supplies evidence and pricing input, but does not authorize listing.

Dianxiaomi real collection is outside this work order. This package produces only dry-run queue artifacts and does not execute live business actions.
