# Koko Running v1.0.0 用户交付摘要

本包是交付给用户的 dry-run/offline fixture 选品决策交付包，服务于用户真实决策与验收。

## 本次用户任务

用高增长模型，从 Amazon 找运动跑步腰包类候选，排除带电、液体、食品、儿童用品、医疗宣称和明显品牌侵权风险等风险品，匹配 1688 货源，并选择适合进入店小秘采集队列的商品。

## 交付结论

- 推荐采集：无
- 仅供参考：`temu-run-v100-001`
- 放弃：`amazon-run-v100-001`、`1688-koko-run-v100-neg-pack`、`1688-koko-run-v100-neg-armband`、`673765443659`
- 店小秘 dry-run queue：空
- Active acceptance scenario：`user_test_20260613_high_threshold_selection`

## 用户该怎么看

- Amazon 商品必须同时通过基础门禁和 active acceptance scenario，才可以作为采集候选；
- Temu 商品只能作为趋势参考，不能直接采集；
- 1688 相似结果必须通过 exact same-product gate；
- 验收字段缺失或超过阈值时不能硬凑 pass；
- 相近用途但非确定同款的候选必须放弃；
- live 采集前仍需用户确认账号授权、风控状态和采集策略。

## 证据入口

- 用户交付报告：`user-delivery-package/delivery_report.md`
- 用户验收清单：`user-delivery-package/acceptance_checklist.md`
- 机器交付索引：`user-delivery-package/delivery_index.json`
- 决策结果：`out/koko_v100_value_loop_result.json`
- 视觉证据：`out/contact_sheets/*.svg`

## 边界

本包没有执行 live network 调用、真实采集、真实上架或真实发布。它证明的是用户决策闭环和 dry-run queue 门禁。
