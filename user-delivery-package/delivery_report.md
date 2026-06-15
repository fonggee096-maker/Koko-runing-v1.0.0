# Koko Running v1.0.0 用户交付报告

## 1. 本次用户任务

运营目标：用高增长模型，从 Amazon 找运动跑步腰包类可上架候选，排除带电、液体、食品、儿童用品、医疗宣称和明显品牌侵权风险等风险品，匹配 1688 货源，并选择适合进入店小秘采集队列的商品。

交付状态：`dry-run` / `offline fixture`。

本报告用于用户判断本次选品决策是否可接受，不代表已经执行真实采集、真实上架或真实发布。

## 2. Koko 使用的判断框架

Koko 在本次交付中采用三层判断：

1. 运营模型：按高增长模型和用户排除条件筛选候选。
2. 来源门禁：Amazon 可进入 listing candidate；Temu 默认 `reference_only`，不能直接进入采集。
3. 同款、风险与用户验收场景：对 1688 候选做图文/规格/价格/风险判断，并按 active acceptance scenario 做最终采集门禁。只有所有门禁均 pass 的 Amazon 商品才能进入店小秘 dry-run queue。

本次 active acceptance scenario：`user_test_20260613_high_threshold_selection`。

## 3. 交付结果总览

| 分组 | 商品/候选 | 结论 | 用户动作 |
| --- | --- | --- | --- |
| 推荐采集 | 无 | blocked by acceptance gate | 本轮不进入店小秘 dry-run queue |
| 放弃 | `amazon-run-v100-001` + `1688-koko-run-v100-001` | reject / 放弃 | 基础同款和视觉证据通过，但 active acceptance scenario 未通过 |
| 仅供参考 | `temu-run-v100-001` | reference_only / 仅供参考 | 只能看趋势，不能直接采集 |
| 放弃 | `1688-koko-run-v100-neg-pack` | reject / 放弃 | 不进入采集 |
| 放弃 | `1688-koko-run-v100-neg-armband` | reject / 放弃 | 不进入采集 |
| 放弃 | `673765443659` | reject / 放弃 | 不进入采集 |

## 4. 为什么本轮没有推荐采集商品

本轮结论：无推荐采集，店小秘 dry-run queue 为空。

被拦截来源：`amazon-run-v100-001`

匹配货源：`1688-koko-run-v100-001`

判断：放弃，不进入店小秘 dry-run queue。

原因：

- 来源是 Amazon，且 1688 候选通过 exact same-product 与视觉证据；
- 但 active acceptance scenario 未通过，不能被提升为 pass；
- 月销量超过本场景上限 3000；
- 上架时间超过本场景 90 天窗口；
- 功能性文本证据、变体数、卖家数、Temu 同款数等验收字段仍缺证据或需复核；
- Koko 因此没有硬凑推荐采集项。

证据：

- 交付索引：`user-delivery-package/delivery_index.json`
- 决策结果：`out/koko_v100_value_loop_result.json`
- 视觉证据：`out/contact_sheets/amazon-run-v100-001_1688-koko-run-v100-001.svg`

## 5. Temu 样本为什么只能参考

Temu 样本：`temu-run-v100-001`

判断：仅供参考。

原因：

- Temu 来源默认 `reference_only`；
- Temu 热卖或趋势信号不能直接转成店小秘采集动作；
- Koko 只允许它用于趋势观察和 Amazon 交叉验证；
- 它不会进入店小秘 dry-run queue。

用户动作：可以参考趋势，不要直接上架。

## 6. 放弃项为什么不能采集

### `1688-koko-run-v100-neg-pack`

判断：放弃。

原因：货源候选与目标商品存在包装/组合形态差异，不能当作确定同款。

### `1688-koko-run-v100-neg-armband`

判断：放弃。

原因：商品结构和用途细节不满足 exact same-product gate，不能进入采集。

### `673765443659`

判断：放弃。

原因：虽然属于相近用途，但包装、颜色、轮廓结构、开口方式、配件和手机窗口布局不一致。Koko 判定为假同款/非确定同款，不进入采集。

## 7. 店小秘 dry-run queue

本次进入店小秘 dry-run queue 的商品数量：0。

未进入 queue 的包括：

- `amazon-run-v100-001`：基础同款和视觉证据通过，但 active acceptance scenario 未通过；
- Temu reference_only 样本；
- 所有 reject 候选；
- 所有 exact same-product gate 未通过的 1688 候选。

## 8. 用户验收建议

用户可以按以下问题验收本次交付：

1. 是否认可本次运营目标和排除条件；
2. 是否认可 Temu 只能作为趋势参考，不直接采集；
3. 是否认可本轮没有推荐采集项，因为 active acceptance scenario 未通过；
4. 是否认可 `673765443659` 等候选因非确定同款被放弃；
5. 是否确认进入 live 前需要再检查账号、授权、风控和采集策略。

## 9. 交付边界

本报告是 dry-run/offline fixture 用户交付报告，不代表已经进行真实平台调用、真实采集、真实上架或真实发布。下一步如果进入 live，需要单独执行真实链路验证并重新生成 live 交付结果。
