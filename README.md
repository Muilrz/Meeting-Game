# Meeting-Game

硕士学位论文项目：**基于大语言模型多智能体仿真的团队协调博弈与调度机制研究**（南方科技大学 商学院 管理科学与工程）。

**研究问题**　未指定团队目标时，AI 的协调行为是否体现出对队友收益的正向权重？当成员的行为和可用信息不同时，管理者应把叫停生产的权力交给谁，何时改变投票门槛？

**技术报告**　[AI 团队何时应该开会？](docs/TECHNICAL_REPORT.md) · [PDF 版](docs/TECHNICAL_REPORT.pdf) · [技术路线](docs/TECHNICAL_ROUTE.pdf)

**实验复现**　[下载完整复现包](https://github.com/Muilrz/Meeting-Game/archive/refs/heads/replication-540.zip) · [复现步骤](replication/README.md) · [实验设计](docs/DESIGN.md) · [数据字典](docs/DATA_GUIDE.md) · [主结果](results/formal_synthesis/) · [辅助分析](results/supplement/)

**核心发现**　中性提示下，AI 成员的投票表现出自发的亲社会倾向。在本人无积压、开会预计降低本人长期收益并提高团队长期收益的关键时刻，公开全票组约一半的选择支持开会。“自发”指未明确指定团队目标。组织能从这种倾向中获得多少收益，取决于投票门槛如何影响会议时机。

| 研究任务 | 核心问题 | 证据 |
|---|---|---|
| 行为发现 | 成员何时为队友承担停工成本？ | 固定正式收益模型后，公开中性全票组旧批 108/218、正式批 140/244 次赞成。各批重估后方向一致。 |
| 结构建模 | 队友收益是否有额外解释力？ | 加入队友收益后，公开、私有两种信息条件的五折留出预测均有改善。 |
| 机制设计 | 管理者如何选择会议门槛？ | 三个实测门槛中，两票制在六组的平均每轮产出均最高。状态切换相对固定两票的每轮预测增益为 0.01647（经验响应）和 0.03119（结构响应）。 |

四名成员在 18 个条件下共完成 540 局博弈，产生 106,436 张有效选票。技术报告区分实际行为、拟合收益与调度推演。[估计口径说明](docs/DECISIONS.md#d-021-参数比较与报告规范)

[补充分析](docs/SUPPLEMENT.md) · [跨批关键票](results/review/pivotal_batches.csv) · [调度模型对照](results/review/policy_bridge.csv) · [学术复核记录](docs/ACADEMIC_REVIEW.md)

历史批次与单轮分配只用于补充检查。静态分配中的有成本让利很少，动态投票结果不能直接外推为跨任务固定偏好。动态调度尚未在线实测。

## 相关研究记录

**[前期探索报告（含历史对照）：好规则不需要好人](docs/RESEARCH_REPORT.md)**　公开信息下，把成员目标从自利换成团队，全票制每轮产出提高 0.445，两票制只变化 0.007。门槛与受影响人数匹配时，自利成员也能接近社会最优。这是探索性发现，报告列出证据强度、对现有结论的修正和下一步实验。

| 从研究问题进入 | 样本与主要发现 |
|---|---|
| [直接收益选择能否预测开会投票？](results/or4ai_information/preference/direct_v1/REPORT.md) | 三项选择任务共 1,128 次独立调用。主实验中，模型仅在 5/384 次有代价的选择中让利。自己无损失时 48/48 次选择增加队友收益。 |
| [α 的稳定性与参数恢复](results/or4ai_information/stability/REPORT.md) · [替代估计与跨批预测](results/or4ai_information/preference/REPORT.md) | 动态 α 对开会投票有预测价值。独立选择实验未支持把它解释为固定的、可跨任务迁移的亲社会偏好。 |
| [目标干预和两票制](results/or4ai_formal_public_v1/REPORT.md) | 公开信息 270 局。中性提示下改用两票制提高了每轮产出。相较只强调团队目标，增量差仍有不确定性。 |
| [信息透明度、投票一致性与 α 复现](results/or4ai_information/REPORT.md) | 公开与私有配对 360 局。中性全票组公开后个人赞成率下降，实际会议从 87 次增至 134 次，每轮产出提高 9.20%。这一产出幅度[未在批次 03 复现](docs/RESEARCH_REPORT.md#71-需要修正或谨慎表述的地方)（约 0.6%，区间含零）。 |
| [实验材料与离线复算](docs/FORMAL_ARCHIVE.md) | 两项分析共用 180 局公开一票与全票数据。可查看配置、原始记录、校验步骤、参数估计、稳健性检验和结果表。 |

## 从哪里开始读

| 文件 | 内容 |
|---|---|
| [`docs/RESEARCH_REPORT.md`](docs/RESEARCH_REPORT.md) | 前期研究记录与历史对照 |
| [`docs/PLAN.md`](docs/PLAN.md) | 总计划、各 Phase 步骤与进度 |
| [OR4AI 实验方案](docs/OR4AI.md) | 两项优先实验、分组、比较标准、复现命令与最终交付 |
| [逐局事后追问](docs/POSTHOC.md) | 选票筛查、匹配对照、追问模板、批次 03 离线统计 |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | 每个设计选择的理由 |
| [`docs/项目交接_HANDOFF.md`](docs/项目交接_HANDOFF.md) | 项目背景、评审意见、禁忌清单 |

**独立补充材料**　[批次 03 事后追问预试](supplements/posthoc_pilot/)仅用于评估追问方法，未纳入主实验的参数估计或机制比较。

## 目录

```
├── docs-background/   旧材料（开题报告、答辩记录、参考文献、模板），只读，不再往里加东西
├── docs/              新产出的文档：计划、决策、各 Phase 规格说明
├── src/meeting_game/  Python 包：环境、benchmark、LLM agent、实验、分析
├── configs/           实验配置（一次运行对应一份配置）
├── prompts/           prompt 模板，按版本存
├── data/
│   ├── raw/           LLM 原始日志（完整请求与响应）
│   ├── processed/     整理后的 agent-round 表
│   └── annotations/   文本编码与人工标注
├── results/           表格与图
├── scripts/           命令行入口
└── tests/             单元测试与文献复现检查
```

## 使用完整仓库离线复算

在仓库根目录运行以下命令。主程序核对六张结果表，辅助程序核对逐局产出、路径配对、两票状态、赞成票分布与独立选择。安装依赖后，三项核验均无需模型密钥。

```bash
uv sync --frozen --python 3.12
uv run --frozen python scripts/formal_synthesis.py --verify
uv run --frozen python scripts/supplement.py --verify
uv run --frozen python scripts/review_checks.py --verify
```

在第一条分析命令后加 `--bootstrap` 可核对 400 次参数重估区间。第三条分析命令核对历史逐轮表、关键票和调度模型。在第二条分析命令后加 `--theory` 可复算 39 组均衡结果。使用独立复现包时，解压后按包内说明运行 `python reproduce.py standard`。

## 开发环境

使用 [uv](https://docs.astral.sh/uv/) 管理 Python 环境：

```bash
uv sync
uv run pytest
```

调用 LLM 需要在根目录建 `.env`（参考 `.env.example`），该文件不进 git。

## 历史实验入口

Phase 1.6 的 03 批使用 GPT-6 Luna / en_v1 / low，四个条件各 30 局。启动命令和输出路径见 [批次 03 手动运行](docs/phase1/prompt-design.md#6-批次-03-手动运行)。其他实验按 [总计划](docs/PLAN.md) 选做。
