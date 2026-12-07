# claude_analysis：基于批次 03 的 Task 1–3 独立重做（Claude）

本目录是对第一个正式批次 03（GPT-6 Luna / en_v1 / low，PC/PP × private/public，每条件 30 局）的**独立重做**。
它与此前 Codex 的产出完全分开：

- 不读取、不引用 `results/`、`data/processed/`、`data/annotations/`、`scripts/analyze_*`、`scripts/validate_*`、`scripts/*task3*` 中的任何内容；
- 只用原始日志 `data/raw/phase1_6_batch03_luna_en_v1/` 和项目在 Phase 1.1–1.3 写好的环境 / DP / 反事实代码 `src/meeting_game/`；
- 所有新代码和结果都在本目录下，不修改仓库其他文件。

## 文档

| 文档 | 内容 | 适合 |
|---|---|---|
| [FULL_REPORT.md](FULL_REPORT.md) | **总汇报**：按 Task 1 / 2 / 3 分阶段，每阶段依次是方法 → 过程 → 结果（表 + 图）→ 分析小结；含补充分析、分析决策和复现表 | 完整汇报、分阶段阅读 |
| [TASK1_REPORT.md](TASK1_REPORT.md) · [TASK2_REPORT.md](TASK2_REPORT.md) · [TASK3_REPORT.md](TASK3_REPORT.md) | **分阶段文档**：总汇报按 Task 拆开，每份独立包含主要发现、方法、过程记录、结果（表 + 图）、小结、本阶段的分析决策和复现命令 | 只看某一阶段 |
| [REPORT.md](REPORT.md) | 只讲结果与结论的精简版 | 快速看结论 |
| [METHODS.md](METHODS.md) | 最细的方法：推导、全部参数、过程日志、决策 C-01–C-14 | 逐项复现、写论文方法部分 |
| README.md（本文） | 文件说明与运行命令 | 复现 |

## 文件

| 文件 | 作用 |
|---|---|
| `common.py` | 读日志、构造决策表与团队轮次表、FB / 理性均衡参照 |
| `textcode.py` | 理由文本的关键词编码本（只读文本，天然是 text-only 盲编码）、规则误读标记、文本隐含行动 |
| `behavior_dp.py` | 随机（行为）策略下的精确 DP：团队开会概率、价值、收益差、占用测度、private 条件下的信息平均。利用「生产只会让 (x, τ) 增大」把线性方程组化成三角形，单次求值约 0.03 秒 |
| `qre.py` | 结构 logit 的量化响应不动点（Task 2 → Task 3 的桥梁）；支持每人不同参数、奖励塑造 θ |
| `task1_behavior.py` | Task 1：数据质量、六类指标与两个基准（同一批随机冲击）、2×2 配对自助法、个体 logit、状态—行动映射、策略剖面、文本编码与说法—做法一致性 |
| `task2_structural.py` | Task 2：四种延续假设下的 α、λ；CCP 两步估计；约束估计；按种子自助法；真诚投票 vs 关键票；按种子留出验证；潜类别混合；结构模型的动态回放 |
| `task3_scheduling.py` | Task 3：静态机制网格（含 R&C 各规则族）、自适应编排（精确策略迭代、表格 Q-learning、线性 ADP、成员预期一致版本）、不看 issue 的时间切换规则、1,000 局测试集仿真、稳健性、运营成本与奖励塑造情景 |
| `supplements.py` | 补充分析：固定投票后只换计票门槛的重算与分解（Task 1）、同轮投票相关性的估计与回放（Task 2）、相关投票下的调度比较（Task 3） |
| `sklearn_free.py` | AUC、log loss、Brier |
| `results/task1, task2, task3/` | 表（csv/json）与图（`figures/`） |

## 复现

在仓库根目录运行（依赖与项目相同，无需 API）：

```powershell
uv run python claude_analysis/task1_behavior.py
```

```powershell
uv run python claude_analysis/task2_structural.py
```

```powershell
uv run python claude_analysis/task3_scheduling.py
```

```powershell
uv run python claude_analysis/supplements.py
```

Task 3 依赖 Task 2 的 `results/task2/task2_summary.json`；补充分析依赖前三步的输出（包括 Task 2 生成的 `results/task2/decisions_with_gains.pkl`）。四步在 16 核机器上合计约 30 分钟；Task 3 用多进程。
