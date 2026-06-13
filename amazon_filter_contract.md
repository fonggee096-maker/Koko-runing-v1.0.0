# Amazon Filter Contract

Status: v1.0.0 function-addition contract.

Amazon discovery uses the existing SellerSprite-style parameter dimensions. This contract intentionally does not invent every concrete SellerSprite field name. Unknown platform-specific field mappings remain `pending_mapping` until confirmed from source material.

## Required Shape

```json
{
  "source_platform": "amazon",
  "parameter_source": "sellersprite_style_dimensions",
  "category": {"mapping_status": "pending_mapping"},
  "keywords": {"include": [], "mapping_status": "pending_mapping"},
  "exclude_keywords": {"values": [], "mapping_status": "pending_mapping"},
  "price_band": {"min": null, "max": null, "currency": "USD", "mapping_status": "pending_mapping"},
  "sales": {"mapping_status": "pending_mapping"},
  "growth": {"mapping_status": "pending_mapping"},
  "rating": {"mapping_status": "pending_mapping"},
  "reviews": {"mapping_status": "pending_mapping"},
  "competition": {"mapping_status": "pending_mapping"},
  "custom_limits": {},
  "collection_count": {"max": null}
}
```

## Eligibility

Only Amazon results normalized as `source_role=listing_candidate`, `listing_policy=listing_candidate`, and `collection_eligibility=eligible` can proceed toward the exact same-product gate and Dianxiaomi dry-run queue.

Risk exclusion keywords run after title normalization. Any high-risk keyword match blocks automatic `pass` and routes the candidate to `review` or `reject`.
