# Koko Running v1.0.0 用户验收清单

本清单用于用户验收 Koko Running v1.0.0 用户交付包。所有证据均来自 `dry-run` / `offline fixture`，不代表已经执行真实采集、真实上架或真实发布。

## 1. 用户可读性验收

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 用户能看懂本次运营目标 | Pass | `user-delivery-package/delivery_report.md` |
| 用户能看到本轮无推荐采集项及原因 | Pass | `user-delivery-package/delivery_report.md`、`user-delivery-package/delivery_index.json` |
| 用户能看到 Temu 仅供参考 | Pass | `user-delivery-package/delivery_report.md`、`user-delivery-package/delivery_index.json` |
| 用户能看到放弃项和原因 | Pass | `user-delivery-package/delivery_report.md` |
| 用户能看到下一步确认事项 | Pass | `user-delivery-package/delivery_report.md` |

## 2. 决策门禁验收

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| Temu 不进入店小秘 queue | Pass | `user-delivery-package/delivery_index.json` 字段 `reference_only` 与 `queue_source_ids` |
| active acceptance scenario 未通过时不进入 queue | Pass | `user-delivery-package/delivery_index.json` 字段 `queue_source_ids=[]` |
| 负样本被放弃 | Pass | `user-delivery-package/delivery_index.json` 字段 `rejected`，包含 `673765443659` |
| contact sheet 已索引 | Pass | `out/contact_sheets/*.svg` 与 `user-delivery-package/delivery_index.json` |

## 3. 交付边界验收

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 无 live network 调用 | Pass | `user-delivery-package/delivery_index.json` 字段 `live_network_called=false` |
| 无真实业务动作执行 | Pass | `user-delivery-package/delivery_index.json` 字段 `live_business_actions_executed=false` |
| dry-run/offline fixture 边界明确 | Pass | `README.md`、`delivery_report.md`、`delivery_index.json` |
| 敏感信息扫描 clean | Pass | `tests/koko_running/test_koko_v100_user_delivery_package.py` |

## 4. 用户最终验收问题

用户可以按这 5 个问题判断本次交付是否可接受：

1. 我是否认可本次运营目标、模型和排除词；
2. 我是否认可本轮没有推荐采集项，因为 active acceptance scenario 未通过；
3. 我是否认可 Temu 样本只能参考，不能直接采集；
4. 我是否认可 `673765443659` 等 1688 候选不是确定同款，因此应放弃；
5. 我是否确认下一步进入 live 前，需要重新检查账号授权、风控状态和真实采集策略。

## 5. 自动化验收命令

```bash
python -m pytest tests/koko_running/test_koko_v100_user_delivery_package.py tests/koko_running/test_koko_v100_visual_contact_sheet.py tests/koko_running/test_koko_v100_exact_same_product_gate.py tests/koko_running/test_koko_v100_decision_scoring.py -q
python -m json.tool docs/koko-running/v1.0.0-product-package/user-delivery-package/delivery_index.json >/tmp/koko_delivery_index.validated.json
```
