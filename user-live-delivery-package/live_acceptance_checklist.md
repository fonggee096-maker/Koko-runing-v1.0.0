# Live Acceptance Checklist

- Status: `partial`
- Mode: `live`
- Dry run: `false`
- Live network called: `True`
- Live collection result: `blocked`
- Sorftime Amazon: `passed`
- Temu: `passed` / `reference_only`
- 1688 recall: `passed`
- Dianxiaomi handoff: `blocked`

## Boundary

- Temu reference only; no Temu item entered collection.
- Review candidates are waiting for user confirmation; they are not pass.
- Scene6/Dianxiaomi preconfirm ran without --user-confirmed.
- No product was published.
- No secret values are included.
- This package is evidence for Shirley; it does not claim final acceptance.

## Blockers

- manual_review_required_no_pass_for_dianxiaomi_collection: review 商品不能进入店小秘采集队列，必须先完成同款、合规、估算字段或利润人工复核。
- live_sample_limit_reached_no_pass
- manual_review_required_no_pass_for_dianxiaomi_collection: review 商品不能进入店小秘采集队列，必须先完成同款、合规、估算字段或利润人工复核。

## Checklist

- [ ] Shirley confirms live evidence is sufficient.
- [ ] 老方 confirms any required 1688 or Dianxiaomi user action.
- [ ] No secret values are present in artifacts.
- [ ] Temu remains reference_only.
- [ ] No publish action was executed.

## Acceptance Field Matrix

- `B0H4J4V8TY` / `783463707456` / `monthly_sales_600_3000`: `review` - required numeric evidence is missing evidence `{}`
- `B0H4J4V8TY` / `783463707456` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0H4J4V8TY` / `783463707456` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 10.0}`
- `B0H4J4V8TY` / `783463707456` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 17.0}`
- `B0H4J4V8TY` / `783463707456` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0H4J4V8TY` / `618291817815` / `monthly_sales_600_3000`: `review` - required numeric evidence is missing evidence `{}`
- `B0H4J4V8TY` / `618291817815` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0H4J4V8TY` / `618291817815` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 10.0}`
- `B0H4J4V8TY` / `618291817815` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 17.0}`
- `B0H4J4V8TY` / `618291817815` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0H3N5SBWG` / `1049054038235` / `monthly_sales_600_3000`: `review` - required numeric evidence is missing evidence `{}`
- `B0H3N5SBWG` / `1049054038235` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0H3N5SBWG` / `1049054038235` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 4.0}`
- `B0H3N5SBWG` / `1049054038235` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 9.0}`
- `B0H3N5SBWG` / `1049054038235` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 18.0}`
- `B0H3N5SBWG` / `1049054038235` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0H3N5SBWG` / `1049054038235` / `profit_opportunity`: `reject` - net margin is below threshold evidence `{"margin": -0.7785}`
- `B0H3N5SBWG` / `1007623826270` / `monthly_sales_600_3000`: `review` - required numeric evidence is missing evidence `{}`
- `B0H3N5SBWG` / `1007623826270` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0H3N5SBWG` / `1007623826270` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 4.0}`
- `B0H3N5SBWG` / `1007623826270` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 9.0}`
- `B0H3N5SBWG` / `1007623826270` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 18.0}`
- `B0H3N5SBWG` / `1007623826270` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0H3N5SBWG` / `1007623826270` / `profit_opportunity`: `reject` - net margin is below threshold evidence `{"margin": -0.7598}`
- `B0GJZMYNMF` / `1034358706712` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GJZMYNMF` / `1034358706712` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 5.0}`
- `B0GJZMYNMF` / `1034358706712` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 9.0}`
- `B0GJZMYNMF` / `1034358706712` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 6.0}`
- `B0GJZMYNMF` / `1034358706712` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GJZMYNMF` / `1034358706712` / `profit_opportunity`: `reject` - net margin is below threshold evidence `{"margin": 0.318}`
- `B0GJZMYNMF` / `973450829792` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GJZMYNMF` / `973450829792` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 5.0}`
- `B0GJZMYNMF` / `973450829792` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 9.0}`
- `B0GJZMYNMF` / `973450829792` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 6.0}`
- `B0GJZMYNMF` / `973450829792` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GF128CP8` / `935950656855` / `monthly_sales_600_3000`: `reject` - value is above maximum 3000 evidence `{"value": 3500.0}`
- `B0GF128CP8` / `935950656855` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GF128CP8` / `935950656855` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 9.0}`
- `B0GF128CP8` / `935950656855` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 7.0}`
- `B0GF128CP8` / `935950656855` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 10.0}`
- `B0GF128CP8` / `935950656855` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GF128CP8` / `935950656855` / `profit_opportunity`: `reject` - net margin is below threshold evidence `{"margin": 0.024}`
- `B0GF128CP8` / `585562365974` / `monthly_sales_600_3000`: `reject` - value is above maximum 3000 evidence `{"value": 3500.0}`
- `B0GF128CP8` / `585562365974` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GF128CP8` / `585562365974` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 9.0}`
- `B0GF128CP8` / `585562365974` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 7.0}`
- `B0GF128CP8` / `585562365974` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 10.0}`
- `B0GF128CP8` / `585562365974` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GKFN7K3Z` / `823233558104` / `monthly_sales_600_3000`: `reject` - value is above maximum 3000 evidence `{"value": 5500.0}`
- `B0GKFN7K3Z` / `823233558104` / `functional_non_aesthetic_product`: `reject` - value is not allowed evidence `{"value": "review"}`
- `B0GKFN7K3Z` / `823233558104` / `qualification_risk_exclusion`: `reject` - excluded terms found evidence `{}`
- `B0GKFN7K3Z` / `823233558104` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GKFN7K3Z` / `823233558104` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 4.0}`
- `B0GKFN7K3Z` / `823233558104` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 13.0}`
- `B0GKFN7K3Z` / `823233558104` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 5.0}`
- `B0GKFN7K3Z` / `823233558104` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GKFN7K3Z` / `823233558104` / `profit_opportunity`: `reject` - net margin is below threshold evidence `{"margin": -0.8106}`
- `B0GKFN7K3Z` / `1036964541965` / `monthly_sales_600_3000`: `reject` - value is above maximum 3000 evidence `{"value": 5500.0}`
- `B0GKFN7K3Z` / `1036964541965` / `functional_non_aesthetic_product`: `reject` - value is not allowed evidence `{"value": "review"}`
- `B0GKFN7K3Z` / `1036964541965` / `qualification_risk_exclusion`: `reject` - excluded terms found evidence `{}`
- `B0GKFN7K3Z` / `1036964541965` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GKFN7K3Z` / `1036964541965` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 4.0}`
- `B0GKFN7K3Z` / `1036964541965` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 13.0}`
- `B0GKFN7K3Z` / `1036964541965` / `temu_competition_0_2`: `reject` - value is above maximum 2 evidence `{"value": 5.0}`
- `B0GKFN7K3Z` / `1036964541965` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GKFN7K3Z` / `1036964541965` / `profit_opportunity`: `reject` - net margin is below threshold evidence `{"margin": -0.1515}`
- `B0GYD5X9SC` / `1054038252015` / `monthly_sales_600_3000`: `review` - required numeric evidence is missing evidence `{}`
- `B0GYD5X9SC` / `1054038252015` / `qualification_risk_exclusion`: `reject` - excluded terms found evidence `{}`
- `B0GYD5X9SC` / `1054038252015` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GYD5X9SC` / `1054038252015` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 4.0}`
- `B0GYD5X9SC` / `1054038252015` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 3.0}`
- `B0GYD5X9SC` / `1054038252015` / `temu_competition_0_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 2.0}`
- `B0GYD5X9SC` / `1054038252015` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- `B0GYD5X9SC` / `821470393164` / `monthly_sales_600_3000`: `review` - required numeric evidence is missing evidence `{}`
- `B0GYD5X9SC` / `821470393164` / `qualification_risk_exclusion`: `reject` - excluded terms found evidence `{}`
- `B0GYD5X9SC` / `821470393164` / `ip_logo_patent_visual_review`: `review` - logo / patent / product-body IP risk requires visual review evidence `{}`
- `B0GYD5X9SC` / `821470393164` / `variant_count_le_3`: `reject` - value is above maximum 3 evidence `{"value": 4.0}`
- `B0GYD5X9SC` / `821470393164` / `seller_count_ge_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 3.0}`
- `B0GYD5X9SC` / `821470393164` / `temu_competition_0_2`: `review` - estimated numeric evidence is inside required range; manual verification required evidence `{"evidence_quality": "estimated", "value": 2.0}`
- `B0GYD5X9SC` / `821470393164` / `1688_exact_same_supplier`: `review` - exact gate did not pass evidence `{"gate_status": "reject"}`
- Matrix truncated in markdown; full rows in result JSON: `249` rows.
