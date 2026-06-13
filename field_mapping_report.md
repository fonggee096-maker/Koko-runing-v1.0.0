# Koko Running v1.0.0 Field Mapping Report

This step completed the offline field mapping layer for the narrow-sample pre-live gate. No live Sorftime, Aliprice, 1688, Dianxiaomi, or account-backed collection action was executed.

## Completed Offline

- Amazon raw fixture fields normalize to Koko `source_product` and become `listing_candidate`.
- Temu raw fixture fields normalize to Koko `reference_product` with `listing_policy=reference_only`, `collection_eligibility=not_eligible`, and `listing_allowed=false`.
- Aliprice reverse lookup fixture normalizes to Amazon-only cross-validation and does not make Temu collectible.
- 1688 fixture candidate normalizes to Koko `supplier_candidate`.
- Dianxiaomi dry-run queue item is built only from Amazon + pass + eligible + supplier + pricing.
- Dry-run output now includes `field_mapping_validated=true` and `normalized_records`.

## Remaining Before Narrow-Sample Live

Residual `pending_mapping` remains by design:

- Live Sorftime Amazon metric keys and value semantics.
- Live Sorftime Temu trend/ranking metric keys and value semantics.
- Live Aliprice reverse lookup trace/request identifiers and confidence fields.
- Live 1688 image-search/MCP ranking metadata.
- Real Dianxiaomi dry-run/import payload field names and validation response.

These fields require schema capture from a narrow, credential-safe live validation pass before any real queue collection is allowed.
