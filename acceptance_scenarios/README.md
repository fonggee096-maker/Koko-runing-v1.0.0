# Koko Acceptance Scenarios

This directory stores user/task-level acceptance gate configs.

Koko decision logic stays stable:

1. Normalize Amazon / Temu / 1688 evidence.
2. Apply source policy, same-product gate, risk scoring, and profit scoring.
3. Evaluate one or more acceptance scenarios.
4. Report `pass / review / reject / blocked` with criterion-level reasons.

The 2026-06-13 user test is one scenario:

- `user_test_20260613_high_threshold_selection.json`

It is not the universal Koko product logic. Other users can define different sales windows, category rules, risk exclusions, margin thresholds, fulfillment requirements, or manual review requirements while reusing the same evaluator and report format.

Task intent metadata can be defined with `task_profile`:

- `model_id`
- `model`
- `category`
- `exclusions`
- `target_count`

`model_id` should reference the migrated static parameter model registry in `../p0-implementation/static_parameter_models.json`. Unsupported Sorftime filters remain visible in `selected_parameter_model.unsupported_filters`; Koko must not silently drop them or claim they were applied.

Task-level requirements can be defined with `task_requirements`:

- `min_product_count`
- `min_distinct_categories`
- `reject_duplicate_categories`

If `task_requirements` is omitted, Koko does not apply a hidden 20-product or 20-category default.

Supported criterion types are implemented in `koko_acceptance_gate.py`:

- `number_range`
- `days_since_date_max`
- `enum_any`
- `text_terms`
- `exact_gate`
- `supplier_present`
- `profit_margin_min`
- `manual_review`

Missing evidence should not be treated as pass. Use `missing_status` when a scenario needs a stricter missing-data behavior than the default `review`.
