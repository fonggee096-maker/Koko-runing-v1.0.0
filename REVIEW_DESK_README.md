# Koko Running 本地审核台

Koko Running 本地审核台是 v1.0.0 的无端口桌面人工审核入口。

Linux 自用版和 Windows 11 用户交付版共用同一个 `koko_review_desk.py`。它不会启动 WebUI，也不会占用 localhost 端口。

## 能做什么

- 读取本地 Koko Running 输出结果。
- 展示 Amazon 候选和 1688 货源候选。
- 展示本地商品图片，方便人工核对是否同款。
- 保存 1688 同款审核结论。
- 保存 Logo、专利、欧盟资质、限制类目等合规审核结论。
- 通过 `koko_agent_api.py` 重新计算人工审核后的决策。
- 显示最新结果是已阻断、待复核，还是可进入采集确认。

它不承载产品决策逻辑，只调用这些共享服务：

- `koko_review_service.py`
- `koko_collection_service.py`
- `koko_agent_api.py`

## Linux 运行

检查本机环境和审核数据：

```bash
python scripts/koko_review_desk.py --check
```

打开桌面审核台：

```bash
scripts/run_koko_review_desk_linux.sh
```

等价的直接命令：

```bash
python scripts/koko_review_desk.py --toolkit tk
```

## Windows 11 运行

Windows 用户双击或在命令行运行：

```bat
scripts\run_koko_review_desk_windows.cmd
```

等价的直接命令：

```bat
python scripts\koko_review_desk.py --toolkit tk
```

Windows 字体优先使用微软雅黑 UI、微软雅黑、黑体，避免中文显示成方框。Linux 版优先使用本机 Tk 可识别的黑体类字体。

## 可选 PySide6 模式

PySide6 只作为后续打包方案保留，不是当前默认依赖：

```bash
python -m pip install PySide6
```

安装后可以这样启动：

```bash
python scripts/koko_review_desk.py --toolkit pyside
```

## 安全边界

- 不启动 WebUI 端口。
- 不自动发布商品。
- 待复核商品不会进入店小秘采集。
- 只有 `decision=pass`、`collection_eligibility=eligible`、`queue_eligible=true` 的 Amazon 商品，才允许进入店小秘采集确认流程。
