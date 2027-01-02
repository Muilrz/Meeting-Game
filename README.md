# Meeting-Game

硕士学位论文项目：**基于大语言模型多智能体仿真的团队协调博弈与调度机制研究**（南方科技大学 商学院 管理科学与工程）。

**研究问题**　未指定团队目标时，AI 的协调行为是否体现出对队友收益的正向权重？当成员的行为和可用信息不同时，管理者应把叫停生产的权力交给谁，何时改变投票门槛？

**导师提交版（1229）**　[动态协作中的亲社会行为倾向与团队协调机制设计](https://github.com/Muilrz/Meeting-Game/blob/5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb/MeetingGame_Submission_1209/01_TECHNICAL_REPORT.md) · [下载提交内容](https://github.com/Muilrz/Meeting-Game/archive/5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb.zip) · [原件还原及校验说明](https://github.com/Muilrz/Meeting-Game/tree/f6d23908a4878a8eeccae1e11e120f80acc5c3b2)

预答辩以此版为准。原包内目录名保留为 `MeetingGame_Submission_1209`。运行复现程序请使用下方独立复现包。

**前版技术报告**　[AI 团队何时应该开会？](docs/TECHNICAL_REPORT.md) · [PDF 版](docs/TECHNICAL_REPORT.pdf) · [技术路线](docs/TECHNICAL_ROUTE.pdf)

**实验复现**　[下载完整复现包](https://github.com/Muilrz/Meeting-Game/archive/refs/heads/replication-540.zip) · [复现步骤](replication/README.md) · [实验设计](docs/DESIGN.md) · [数据字典](docs/DATA_GUIDE.md) · [主结果](results/formal_synthesis/) · [辅助分析](results/supplement/)

**核心发现**　中性提示下，AI 成员的投票表现出自发的亲社会倾向。在本人无积压、开会预计降低本人长期收益并提高团队长期收益的关键时刻，公开全票组约一半的选择支持开会。“自发”指未明确指定团队目标。组织能从这种倾向中获得多少收益，取决于投票门槛如何影响会议时机。

| 研究任务 | 核心问题 | 证据 |
|---|---|---|
| 行为发现 | 成员何时为队友承担停工成本？ | 公开中性全票组有 140/244 次赞成。在三种延续策略下，赞成率为 57.4% 至 59.8%。 |
| 结构建模 | 队友收益是否有额外解释力？ | 加入队友收益后，公开、私有两种信息条件的五折留出预测均有改善。 |
| 机制设计 | 管理者如何选择会议门槛？ | 三个实测门槛中，两票制在六组的平均每轮产出均最高。状态切换相对固定两票的每轮预测增益为 0.01647（经验响应）和 0.03119（结构响应）。 |

四名成员在 18 个条件下共完成 540 局博弈，产生 106,436 张有效选票。技术报告区分实际行为、拟合收益与调度推演。[估计口径说明](docs/DECISIONS.md#d-021-参数比较与报告规范)

[补充分析](docs/SUPPLEMENT.md) · [关键票敏感性](results/review/pivotal_sensitivity.csv) · [调度模型对照](results/review/policy_bridge.csv) · [学术复核记录](docs/ACADEMIC_REVIEW.md)

提交版只用 540 局正式实验。投票权重的跨任务适用性仍需检验。动态调度尚未在线实测。

## 前版 PDF 阅读顺序

- 第 1–4 页从关键票识别个人成本，再检查延续策略怎样影响结论。
- 第 5–7 页比较加入队友收益前后的预测，并考察信息与目标指令下的行为权重。
- 第 8–14 页从会议时机和产出比较固定门槛，讨论状态切换的假设和成本边界。

[实验计划](docs/PLAN.md) · [方法决策](docs/DECISIONS.md) · [前期研究档案](RESEARCH_ARCHIVE.md)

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

在仓库根目录运行以下命令。主程序核对六张结果表，辅助程序核对逐局产出、路径配对、两票状态、赞成票分布。主仓库的辅助程序还另行核对独立分配档案，这项检查未纳入提交包。安装依赖后，三项核验均无需模型密钥。

```bash
uv sync --frozen --python 3.12
uv run --frozen python scripts/formal_synthesis.py --verify
uv run --frozen python scripts/supplement.py --verify
uv run --frozen python scripts/review_checks.py --verify
```

在第一条分析命令后加 `--bootstrap` 可核对 400 次参数重估区间。第三条分析命令核对正式样本的三种延续策略与调度模型。在第二条分析命令后加 `--theory` 可复算 39 组均衡结果。使用独立复现包时，解压后按包内说明运行 `python reproduce.py standard`。

## 开发环境

使用 [uv](https://docs.astral.sh/uv/) 管理 Python 环境：

```bash
uv sync
uv run pytest
```

调用 LLM 需要在根目录建 `.env`（参考 `.env.example`），该文件不进 git。
