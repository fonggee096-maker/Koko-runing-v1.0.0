# Koko Running v1.0.0

Koko Running 是面向跨境卖家的选品与货源决策型数字员工产品包。

核心定位：跨境选品经验系统 + MCP 执行引擎 + 上架决策闭环。

一句话：别人用 MCP 得到一堆商品数据；Koko Running 给用户一个可执行的上品决策。

## 新手图文教程

第一次使用请先看：

- [Koko Running 新手图文教程：只用 Hermes Agent 操作](docs/koko-hermes-desktop-reviewer-tutorial.md)

## 本版本包含

- Koko Running v1.0.0 产品合同与边界文档
- Amazon / Temu / 1688 / 店小秘价值闭环脚本
- WebUI 人工审核采集工作台
- 用户交付包与 live 交付证据
- P1.2 审核体验修正：风险解释、Temu reference_only 说明、一品多候选依据、审核动作首屏可见

## 启动审核工作台

新手不要手动执行命令，直接在 Hermes Agent 里说：

```text
请帮我打开 Koko 桌面审核器。不要打开 WebUI，不要让我手动敲命令。
```

下面是开发者可选方式，新手可以跳过：

```bash
python scripts/koko_review_webui_server.py --host 127.0.0.1 --port 8787
```

打开：

```text
http://127.0.0.1:8787/
```

## 产品边界

- Temu 默认 `reference_only`，只做趋势参考，不直接进入店小秘采集。
- Amazon 来源才可进入 listing candidate。
- 店小秘只进入草稿/预确认队列，不自动发布。
- 用户负责最终确认。

## 当前验收结果

在源工程内完成验收：

- Koko 合同测试：30 passed
- Koko 全量测试：109 passed, 1 skipped
- 交付包敏感扫描：0 命中
- WebUI 浏览器验收：审核动作列首屏可见，Temu 本地结果页可打开，风险分析与图片证据页可读

## 安全说明

本仓库不应包含 API Key、Cookie、访问令牌或本机 Hermes profile 配置。
