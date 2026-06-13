# Koko Running WebUI 审核工作台

启动本地 WebUI：

```bash
python docs/koko-running/v1.0.0-product-package/scripts/koko_review_webui_server.py --host 127.0.0.1 --port 8787
```

打开 `http://127.0.0.1:8787`。页面会展示 Koko 从运营任务解析、Amazon 机会发现、Temu 趋势参考、1688 货源匹配、Koko 决策评分、用户审核确认到店小秘草稿采集的全过程。

审核流程：

1. 逐行查看商品、1688 货源、图片证据和 Koko 判断。
2. 对每行选择“通过 / 不通过 / 待复核”，可填写备注或选择原因。
3. 勾选框和“通过”等价；只有可采集的 Amazon 行会进入队列。
4. Temu 永远是 reference_only，只做趋势参考，不允许采集。
5. reject/blocked、缺少 `product_url`、待复核和不通过的行不可进入采集队列。
6. 点击“保存勾选”会写入 `out/koko_review_approval_state.json`。
7. 点击“采集”会生成 `out/koko_review_selected_collection_queue.json`，并走安全 preconfirm 检查。

安全边界：

- 默认采集按钮只生成 preconfirm 队列，不触发真实店小秘采集。
- 默认不会发布，`publish_attempted=false`。
- WebUI 和报告不输出账号、密码、API key、浏览器会话值或 token。
- 遇到登录、验证码、滑块、风控时，应返回 blocked，不做绕过。

真实采集开关：

```bash
python docs/koko-running/v1.0.0-product-package/scripts/koko_review_webui_server.py --allow-live-collect
```

即使服务启动时传入 `--allow-live-collect`，前端或调用方仍必须在 `/api/collect` 请求体里显式传 `live=true`，才会进入用户确认采集模式。发布仍保持关闭，`publish_attempted` 必须为 `false`。

审核记录：

- 用户审核记录保存在 `out/koko_review_approval_state.json`。
- `row_reviews` 保存每行的审核动作、原因和备注。
- 兼容旧的 `selected_ids`，但服务端会清洗非法、不可采或 Temu reference_only 行。

验收命令：

```bash
python docs/koko-running/v1.0.0-product-package/scripts/koko_review_webui_server.py --check-state
python docs/koko-running/v1.0.0-product-package/scripts/koko_review_webui_server.py --check-collect-fixture
```
