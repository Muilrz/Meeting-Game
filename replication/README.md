# Meeting Game｜实验复现说明

**研究题目**　基于大语言模型多智能体仿真的团队协调博弈与调度机制研究

**正式实验原始版本**　 [GitHub 09306b0](https://github.com/Muilrz/Meeting-Game/tree/09306b0658be4d4bbdcc9c77a1100b296b6ec3da)。

**范围**　四人团队在 18 个条件下各运行 30 局，共 540 局。不同条件共用外生路径。补充材料含历史公开中性组 60 局的逐轮摘录与 1,128 次独立分配选择。两项均不计入 540 局。

[下载复现包（ZIP）](https://github.com/Muilrz/Meeting-Game/archive/refs/heads/replication-540.zip) · [浏览复现分支](https://github.com/Muilrz/Meeting-Game/tree/replication-540)

解压后在含有 `reproduce.py` 的目录执行下列命令。直接使用完整仓库时，参阅[仓库复算步骤](../README.md#使用完整仓库离线复算)。

校验清单按分支中保存的文件字节生成。建议直接下载 ZIP，避免 Git 自动转换换行符影响校验。

## 先读哪些材料

1. [技术路线](../docs/TECHNICAL_ROUTE.pdf) 概览研究问题、数据流、估计与机制比较。
2. [技术报告（Markdown）](../docs/TECHNICAL_REPORT.md) 按行为发现、结构建模和机制设计三个任务展开。另附[10 页 PDF](../docs/TECHNICAL_REPORT.pdf)。
3. [数据字典与结果索引](../docs/DATA_GUIDE.md) 将报告结论定位到日志、字段、代码与输出。
4. [实验设计](../docs/DESIGN.md) 列出实验条件、主要检验、独立采集步骤及预算设置。
5. [补充分析](../docs/SUPPLEMENT.md) 说明单轮分配、跨批关键票和两种调度模型的区别。

Windows 建议使用短路径，例如 `D:\MG`。

## 第一步　用 Python 标准库核对文件

```bash
python reproduce.py check
```

程序根据 `SHA256SUMS.txt` 核对文件内容，并检查 540 个日志和 18 行条件统计。若要用电子表格软件编辑 CSV，请另存副本。

## 第二步　准备 Python 3.12 环境

建议使用 uv 与包内的 uv.lock。首次安装通常需要联网下载依赖。以下只需选择一种环境。

```bash
uv sync --frozen --python 3.12
uv run --frozen python reproduce.py standard
```

本次验证环境为 Windows x64、CPython 3.12.9。没有 uv 时，Windows PowerShell 可采用下面的方式。requirements-windows.txt 来自复算环境，其他系统优先使用 uv.lock。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.txt
.\.venv\Scripts\python.exe reproduce.py standard
```

入口脚本从本包 `src` 加载代码并检查来源。运行时保留 Python 默认的断言设置，`-O` 会关闭断言。安装依赖后，所有核验步骤均可离线执行。

## 第三步　选择核验深度

以下命令中的 python 表示已安装项目依赖的解释器。使用 uv 时在前面加 uv run --frozen。

| 命令 | 工作内容 |
|---|---|
| python reproduce.py check | 校验文件完整性及样本总数 |
| python reproduce.py quick | 加查 1,128 次直接选择，逐局统计、两票状态、票数分布和路径稳健性 |
| python reproduce.py standard | 加做全日志逐轮审计、六张主表比对、点估计、交叉验证、调度推演、跨批关键票、结构模型对照、自动化测试 |
| python reproduce.py full | 加做 400 次参数配对重估和 39 行理论均衡检验 |

`PASS` 和所选模式表示核验通过。浮点表的比较容差为 2×10⁻⁶ 量级。出现差异时，记录报错文件名和 Python 版本，并保留原表。单独核验六张主表可运行 `uv run --frozen python scripts/formal_synthesis.py --verify`。省略 `--verify` 会写回结果，请在副本中执行。

## 建议先检查这些数字

| 检查点 | 参考值 | 位置 |
|---|---|---|
| 中性两票每轮产出 | 公开 3.205788，私有 3.179610 | results/formal_synthesis/cells.csv |
| 私有两票相比私有一票，中性 | +0.085660，95% 区间 [0.053888, 0.120477] | contrasts.csv，output、rounds |
| 公开全票中性，事后关键票 | 140 / 244 | pivotal.csv |
| 简化切换相对固定两票 | 模型期望 +0.016473 / 轮 | policies.csv |
| 旧批公开中性全票，固定正式收益模型 | 108 / 218 | results/review/pivotal_batches.csv |
| 状态切换相对固定两票，结构响应 | 模型期望 +0.031190 / 轮 | results/review/policy_bridge.csv |

## 重算原始记录和重新采集的区别

离线核验读取归档日志。重新采集需要独立目录和付费模型账户。同一外生路径固定局长与冲击，模型投票随采样变化。具体步骤见[实验设计与采集](../docs/DESIGN.md)。

## 私有信息检查

`tests/test_information.py` 使用一票和全票的 360 局，复核私有、公开和合并中性组的 α 点值。测试随后把私有组未展示的队友积压统一改为 5，检验估计值是否保持不变。
