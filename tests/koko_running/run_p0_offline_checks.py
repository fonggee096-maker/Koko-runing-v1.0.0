#!/usr/bin/env python3
"""Stdlib runner for Koko P0 offline checks when pytest is unavailable."""

from __future__ import annotations

import test_p0_offline


CHECKS = [
    test_p0_offline.test_required_json_files_are_valid,
    test_p0_offline.test_sorftime_discovery_connected_with_tools,
    test_p0_offline.test_required_sorftime_tools_resolve_with_product_search_fallback,
    test_p0_offline.test_static_parameter_models_migrated_with_unsupported_filters,
    test_p0_offline.test_temu_high_score_is_reference_only_and_not_queued,
    test_p0_offline.test_dianxiaomi_queue_only_accepts_amazon_pass_eligible,
    test_p0_offline.test_adapter_plan_has_no_sensitive_material_and_uses_supplier_matching,
    test_p0_offline.test_adapter_plan_preserves_temu_gate_and_amazon_queue_policy,
    test_p0_offline.test_live_probe_artifacts_are_valid_and_within_call_limits,
    test_p0_offline.test_live_probe_temu_gate_never_enters_queue,
    test_p0_offline.test_live_probe_outputs_have_no_sensitive_material,
    test_p0_offline.test_live_probe_source_image_is_mapped_when_present,
    test_p0_offline.test_visual_product_match_result_json_is_valid,
    test_p0_offline.test_visual_decisions_have_required_gate_fields,
    test_p0_offline.test_visual_semantic_review_layer_prevents_phone_pouch_false_rejects,
    test_p0_offline.test_visual_uses_live_source_image_when_available,
    test_p0_offline.test_visual_missing_source_or_supplier_image_never_passes,
    test_p0_offline.test_visual_temu_gate_cannot_be_bypassed,
    test_p0_offline.test_visual_outputs_have_no_sensitive_material,
]


def main() -> int:
    for check in CHECKS:
        check()
        print(f"PASS {check.__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
