# Koko Running v1.0.0 P0 Value Loop Contract

Status: P0 product package contract.

## Loop Input

One P0 loop accepts:

- One Amazon `listing_candidate`.
- One Temu `reference_only` trend sample.
- One 1688 image-search recall result.
- Optional user custom parameters.

## Source Policy

Amazon:

```json
{
  "source_platform": "amazon",
  "source_role": "listing_candidate",
  "listing_policy": "listing_candidate",
  "collection_eligibility": "eligible"
}
```

Temu:

```json
{
  "source_platform": "temu",
  "source_role": "trend_reference",
  "listing_policy": "reference_only",
  "collection_eligibility": "not_eligible"
}
```

## Required Steps

1. Normalize Amazon as listing candidate.
2. Normalize Temu as reference-only trend evidence.
3. Recall 1688 supplier candidate through direct `ali1688_image_search_crawler_direct.search_1688_by_image_impl`.
4. Run exact same-product gate.
5. Produce `pass`, `review`, `reject`, or `blocked`.
6. Build Dianxiaomi dry-run queue only for Amazon + pass + eligible.
7. Render a readable report.

## Queue Rule

A candidate can enter `dianxiaomi_queue` only if all are true:

- `source_platform=amazon`.
- `decision=pass`.
- `listing_policy=listing_candidate`.
- `collection_eligibility=eligible`.
- `exact_same_product_gate.status=pass`.

Temu samples can never enter `dianxiaomi_queue` in v1.0.0.

## Loop Output

The loop must produce:

- Machine-readable JSON result.
- Readable Markdown report.
- Decision reasons.
- Rejected queue reasons for all non-queued items.
- Confirmation that no live business action was executed.
