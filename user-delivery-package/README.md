# Koko Running v1.0.0 用户交付包

本交付包用于交付给用户完成一次选品决策验收，服务于用户真实决策与验收。

当前版本是 `dry-run` / `offline fixture` 用户交付包：只使用本地样例数据、离线视觉证据和已生成的 dry-run 结果；没有发起 live network 调用，也没有执行真实采集、真实上架或店小秘发布动作。

## 用户能用它判断什么

用户拿到本包后，应能直接判断：

- 本次运营任务是什么；
- Koko 使用了哪个选品模型和哪些排除条件；
- 哪些商品建议采集，或为什么本轮没有建议采集项；
- 哪些商品仅供趋势参考；
- 哪些 1688 候选是假同款或不适合采集；
- 哪些 active acceptance scenario 决定了店小秘 dry-run queue；
- 为什么推荐、为什么放弃、下一步需要确认什么。

## 交付文件

- `delivery_report.md`: 用户交付报告，给出推荐采集、仅供参考、放弃和下一步确认事项。
- `product_value_story.md`: 用户交付价值说明，说明 Koko 如何把 MCP 数据转成可执行决策。
- `acceptance_checklist.md`: 用户验收清单与证据路径。
- `delivery_index.json`: 机器可读交付索引。
- `delivery_summary.md`: 用户交付摘要。

## 本次交付结论

- 推荐采集：无
- 仅供参考：`temu-run-v100-001`
- 放弃：`amazon-run-v100-001`、`1688-koko-run-v100-neg-pack`、`1688-koko-run-v100-neg-armband`、`673765443659`
- 店小秘 dry-run queue：空
- Active acceptance scenario：`user_test_20260613_high_threshold_selection`

## 交付边界

本包证明的是 Koko 的用户决策闭环和 dry-run queue 门禁，不代表已经完成真实平台采集、真实上架或真实发布。进入 live 采集前，仍需用户确认平台账号、授权范围、风控状态和采集策略。
