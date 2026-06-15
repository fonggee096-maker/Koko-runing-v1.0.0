# Koko Running 新手图文教程：从 Hermes Agent 到桌面审核器

这份教程写给第一次使用 Koko Running 的人。你不需要先懂代码，只要会复制命令、打开文件夹、看审核结果即可。

![Koko Running 启动路线](assets/koko-start-flow.svg)

## 你会完成什么

完成后，你会知道：

- 怎样把 Koko Running 下载到电脑。
- 怎样在 Hermes Agent 里打开这个项目。
- 怎样让 Hermes Agent 检查 Koko 是否能运行。
- 怎样打开本地桌面审核器。
- 怎样看图、点审核、保存人工结论。
- 哪些东西不会自动发布，避免误操作。

## 第 0 步：先确认你需要的东西

你需要准备：

- 一台能运行 Python 的电脑。
- 已安装 Git。
- 已安装 Hermes Agent。
- 已经能访问这个仓库：`git@github.com:fonggee096-maker/Koko-runing-v1.0.0.git`

如果你不确定电脑有没有 Python，打开终端运行：

```bash
python --version
```

如果上面不行，再试：

```bash
python3 --version
```

能看到类似 `Python 3.x.x` 就可以继续。

## 第 1 步：下载 Koko Running

打开终端，进入你想存放项目的目录，例如桌面：

```bash
cd ~/Desktop
```

下载仓库：

```bash
git clone git@github.com:fonggee096-maker/Koko-runing-v1.0.0.git
```

进入项目目录：

```bash
cd Koko-runing-v1.0.0
```

你现在所在的文件夹应该能看到这些文件：

```text
README.md
koko_agent_api.py
koko_review_service.py
scripts/
user-live-delivery-package/
webui/
```

## 第 2 步：用 Hermes Agent 打开这个项目

打开 Hermes Agent 后，把工作目录选择为刚才下载的项目目录：

```text
Koko-runing-v1.0.0
```

如果 Hermes Agent 支持直接输入路径，就填你电脑上的完整路径，例如：

```text
/home/frankie/Desktop/Koko-runing-v1.0.0
```

然后在 Hermes Agent 里输入这句话：

```text
请检查这个 Koko Running 项目是否可以运行，并告诉我下一步怎么打开桌面审核器。
```

Hermes Agent 应该会优先运行这个检查命令：

```bash
python scripts/koko_agent_runner.py check
```

如果你的电脑默认命令是 `python3`，就运行：

```bash
python3 scripts/koko_agent_runner.py check
```

看到 JSON 结果里没有明显 `error`，就说明 Koko 的基础入口能被 Hermes Agent 调用。

## 第 3 步：先让 Hermes Agent 读一下审核状态

在 Hermes Agent 里继续输入：

```text
请读取 Koko 当前审核状态。
```

它应该运行：

```bash
python scripts/koko_agent_runner.py review-state
```

你会看到类似这些信息：

```json
{
  "rows": 5,
  "eligible": 3,
  "selected": 0,
  "dianxiaomi_status": "needs_manual_review"
}
```

小白解释：

- `rows`：审核器里有多少条商品候选。
- `eligible`：有多少条进入了人工审核范围。
- `selected`：你已经选中了多少条。
- `needs_manual_review`：还需要人工看图和看风险。

## 第 4 步：打开桌面审核器

桌面审核器是给人看的窗口，不是给 Agent 看的 JSON。

![桌面审核器界面说明](assets/koko-reviewer-map.svg)

### Linux 打开方式

在项目目录里运行：

```bash
scripts/run_koko_review_desk_linux.sh
```

如果脚本打不开，试这个：

```bash
python scripts/koko_review_desk.py --toolkit tk
```

如果你的系统用 `python3`：

```bash
python3 scripts/koko_review_desk.py --toolkit tk
```

### Windows 11 打开方式

双击这个文件：

```text
scripts\run_koko_review_desk_windows.cmd
```

或者在命令行运行：

```bat
scripts\run_koko_review_desk_windows.cmd
```

如果双击后窗口一闪而过，就打开命令行，进入项目目录后运行：

```bat
python scripts\koko_review_desk.py --toolkit tk
```

## 第 5 步：在审核器里看什么

打开后，你主要看三块：

- 左侧候选列表：每一行是一组商品候选。
- 中间图片证据：对比 Amazon 商品和 1688 货源图。
- 右侧审核动作：选择是否同款、是否合规，然后保存。

审核时按这个顺序看：

1. 先看 Amazon 图和 1688 图是不是同款。
2. 再看颜色、规格、套装数量是否明显不一致。
3. 再看是否有 Logo、品牌、专利、医疗宣称、儿童安全等风险。
4. 不确定就不要选通过，先选复核或阻断。
5. 确认后点击保存人工结论。

## 第 6 步：保存后让 Koko 重新计算

保存人工审核结论后，回到 Hermes Agent，输入：

```text
请回放 Koko 人工审核结果，并告诉我哪些商品可以进入采集确认。
```

它应该运行：

```bash
python scripts/koko_agent_runner.py replay
```

回放后，再读取一次状态：

```bash
python scripts/koko_agent_runner.py review-state
```

如果某个商品最后显示为 `pass` 或 `eligible`，它只是“可以进入采集确认”，不是自动发布。

## 第 7 步：理解 Koko 的安全边界

![Koko 安全边界](assets/koko-decision-boundary.svg)

Koko Running 的规则很保守：

- Temu 商品默认只做参考，不直接进入店小秘采集。
- 只有 Amazon 来源商品可以成为上架候选。
- 人工审核没通过的商品不能进入采集队列。
- 通过也不等于自动发布，只是进入下一步人工确认。
- 最终上架、发布、售卖仍然需要用户确认。

## 常见问题

### 1. 运行脚本时提示找不到 Python

先安装 Python，然后重新打开终端。Linux 通常用：

```bash
python3 --version
```

Windows 通常用：

```bat
python --version
```

### 2. 桌面审核器打不开

先运行检查：

```bash
python scripts/koko_review_desk.py --check
```

如果你的系统是 `python3`：

```bash
python3 scripts/koko_review_desk.py --check
```

把报错发给 Hermes Agent，让它按报错修。

### 3. 我看不到图片

这通常表示本地运行证据没有生成，或者图片路径换了。先让 Hermes Agent 读取审核状态：

```bash
python scripts/koko_agent_runner.py review-state
```

如果状态里没有可审核行，先运行一次 live 或使用已有交付包里的审核数据。

### 4. 我可以直接一键发布吗

不可以。Koko v1.0.0 的定位是“上品决策”和“采集确认”，不是自动发布工具。

## 给 Hermes Agent 的推荐提示词

你可以直接复制这些话给 Hermes Agent：

```text
请检查 Koko Running 项目运行环境。
```

```text
请读取 Koko 当前审核状态，并用小白能懂的话解释 rows、eligible、selected。
```

```text
请告诉我如何打开 Koko 桌面审核器。
```

```text
我已经保存人工审核结论，请回放审核结果，并告诉我哪些商品可以进入采集确认。
```

## 最短使用路线

如果你只想按最短路径跑通：

```bash
git clone git@github.com:fonggee096-maker/Koko-runing-v1.0.0.git
cd Koko-runing-v1.0.0
python scripts/koko_agent_runner.py check
python scripts/koko_agent_runner.py review-state
python scripts/koko_review_desk.py --toolkit tk
```

保存人工审核后：

```bash
python scripts/koko_agent_runner.py replay
python scripts/koko_agent_runner.py review-state
```
