# Koko Running v1.0.0 Live Schema Probe

- Run ID: `koko-live-schema-20260612T160440Z-98d1c79e`
- Status: `partial`
- Dry run: `False`
- Live probe attempted: `True`
- Live network called: `True`
- Live business actions executed: `False`
- Max samples/items per source class: `1`
- Secret values printed: `False`

## Probe Summary

### amazon

- Attempted: `True`
- Status: `passed`
- Tool/endpoint: `mcp://sorftime/product_search`
- Blocker: `none`
- Pending updates: `source_metrics can be mapped from observed live Amazon Sorftime keys after adapter hardening.`

### temu

- Attempted: `True`
- Status: `passed`
- Tool/endpoint: `mcp://sorftime/temu_product_search_from_name`
- Blocker: `none`
- Pending updates: `trend_metrics can be mapped from observed live Temu Sorftime keys; listing remains reference_only/not_eligible.`

### aliprice_reverse_lookup

- Attempted: `False`
- Status: `blocked`
- Tool/endpoint: `unconfigured://aliprice_reverse_lookup`
- Blocker: `missing_safe_aliprice_live_tool_or_fixture`
- Pending updates: `pending_mapping remains: no safe live entry was available for this probe.`

### ali1688

- Attempted: `True`
- Status: `passed`
- Tool/endpoint: `artifact://ali1688_image_search_mcp_sample_result.json`
- Blocker: `none`
- Pending updates: `search_trace remains pending_mapping: reused prior safe single-sample 1688 artifact, no new live 1688 call.`

### dianxiaomi_queue_dry_run

- Attempted: `True`
- Status: `passed`
- Tool/endpoint: `local://koko_field_mapping_adapter.build_dianxiaomi_queue_item`
- Blocker: `none`
- Pending updates: `dianxiaomi_payload remains pending_mapping: this probe intentionally generated only a local dry-run queue item.`

## Boundary Checks

- Temu remains `reference_only` and `not_eligible` when normalized.
- Dianxiaomi output is local dry-run queue shape only.
- No Dianxiaomi collection, import, publish, account, or store action was executed.

## Next Action

Use passed live shapes to harden the adapter; provision safe tooling for blocked probes before replacing remaining pending_mapping.
