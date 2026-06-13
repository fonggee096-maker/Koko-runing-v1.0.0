# Koko Running v1.0.0 Live Value-Loop Report

## 业务结论

- 当前状态：`partial`。
- 结论：live 数据获取与决策已有 evidence；Koko Scene6 店小秘采集入口已内化到 Koko package，但真实采集等待用户确认。
- Sorftime Amazon live：`passed`。
- Amazon samples：`5` / sample_limit `5`。
- Temu live reference：`passed`，门禁为 `reference_only`，不进入采集。
- 1688 live recall：`passed`，候选数 `9`。
- 店小秘 live collection：`waiting_user_confirmation`；business action executed=`False`。

## Decisions

- `B07518RBH2` / `amazon`: decision `reject`, judgment `放弃`, score `48`, exact gate `reject`. Reasons: Amazon 月销量 54444，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B07518RBH2` / `amazon`: decision `reject`, judgment `放弃`, score `48`, exact gate `reject`. Reasons: Amazon 月销量 54444，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B07518RBH2` / `amazon`: decision `reject`, judgment `放弃`, score `48`, exact gate `reject`. Reasons: Amazon 月销量 54444，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B017AGGBTU` / `amazon`: decision `reject`, judgment `放弃`, score `52`, exact gate `reject`. Reasons: No 1688 supplier candidate was recalled for this live Amazon sample.
- `B0C2YVTT41` / `amazon`: decision `review_to_user_confirm`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: High-risk exclusion keyword matched; product cannot auto-pass.; Amazon 月销量 24217，需求验证较充分。; 评分 4.7，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B0C2YVTT41` / `amazon`: decision `review_to_user_confirm`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: High-risk exclusion keyword matched; product cannot auto-pass.; Amazon 月销量 24217，需求验证较充分。; 评分 4.7，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B0C2YVTT41` / `amazon`: decision `review_to_user_confirm`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: High-risk exclusion keyword matched; product cannot auto-pass.; Amazon 月销量 24217，需求验证较充分。; 评分 4.7，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B09GLTTGVY` / `amazon`: decision `reject`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: No 1688 supplier candidate was recalled for this live Amazon sample.
- `B07WZZFL9T` / `amazon`: decision `review_to_user_confirm`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: High-risk exclusion keyword matched; product cannot auto-pass.; Amazon 月销量 21501，需求验证较充分。; 评分 4.5，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B07WZZFL9T` / `amazon`: decision `review_to_user_confirm`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: High-risk exclusion keyword matched; product cannot auto-pass.; Amazon 月销量 21501，需求验证较充分。; 评分 4.5，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `B07WZZFL9T` / `amazon`: decision `review_to_user_confirm`, judgment `人工复核`, score `46`, exact gate `reject`. Reasons: High-risk exclusion keyword matched; product cannot auto-pass.; Amazon 月销量 21501，需求验证较充分。; 评分 4.5，用户反馈健康。; 产品潜力指数为负，不能自动通过。
- `601102330899317` / `temu`: decision `reference_only`, judgment `仅供参考`, score `80`, exact gate `not_applicable`. Reasons: Temu 月销量 12728、累计销量 81000，可用于趋势参考。; Temu 在 v1.0.0 只能作为趋势参考，不能进入店小秘采集队列。

## Live Evidence

- `sorftime_amazon_call` attempted=`True` status=`passed` tool=`mcp://sorftime/product_search` calls=`1` samples=`5` blocker=`none`
- `temu_call` attempted=`True` status=`passed` tool=`mcp://sorftime/temu_product_search_from_name` calls=`1` samples=`1` blocker=`none`
- `supplier_recall_call` attempted=`True` status=`passed` tool=`local://koko_1688_image_search.search_1688_by_image` calls=`5` samples=`3` blocker=`none`

## Per Sample Evidence

- `B07518RBH2` suppliers=`3` decision=`recalled` blocker=`none`
- `B017AGGBTU` suppliers=`0` decision=`error` blocker=`unexpected failure: ReadTimeout`
- `B0C2YVTT41` suppliers=`3` decision=`recalled` blocker=`none`
- `B09GLTTGVY` suppliers=`0` decision=`error` blocker=`unexpected failure: ReadTimeout`
- `B07WZZFL9T` suppliers=`3` decision=`recalled` blocker=`none`

## Boundaries

- `mode=live`, `dry_run=false`。
- Temu 永远 `reference_only`，没有进入店小秘采集队列。
- `review_to_user_confirm` 只进入用户确认队列，不等于 pass，不触发自动采集。
- Koko Scene6 店小秘采集入口仅执行未确认态验证；没有传 `--user-confirmed`。
- 未发布真实商品。
- 未打印或写入任何密钥值；产物只保留 key 名称和 redacted shape。

## Blockers / User Action

- UserConfirmationRequired: Koko Scene6 店小秘采集入口已内化到 Koko package；真实店小秘采集需要老方确认后才执行。
- live_sample_limit_reached_no_pass

需要老方处理：
- 老方确认 selected_rows 后，Shirley 才能单独触发 Koko Scene6 wrapper with --user-confirmed；本轮未采集、未发布。
