# Koko Scene6 Dianxiaomi Live Report

## Summary
- Status: `completed`
- Blocked reason: `none`
- Collection attempted: `True`
- Publish attempted: `False`
- Selected rows: `6`

## Boundary

- Koko Scene6 店小秘采集入口已内化到 Koko package；真实店小秘采集需要老方确认后才执行。
- 未传 `--user-confirmed` 时只做 queue/preconfirm 合同验证，不执行店小秘采集或发布。
- Temu 来源不得进入 selected_rows。
- No secret values are included.

## Evidence
- Result JSON: `docs/koko-running/v1.0.0-product-package/out/koko_scene6_confirmed_live_result.json`
- Collector: `scripts/dianxiaomi_collect.py`
- Command: `python scripts/koko_scene6_dianxiaomi_live.py --collection-queue <queue>`
