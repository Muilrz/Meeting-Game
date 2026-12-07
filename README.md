# Meeting-Game

硕士学位论文项目：**基于大语言模型多智能体仿真的团队协调博弈与调度机制研究**（南方科技大学 商学院 管理科学与工程）。

以 LLM-agent 作为可控、可复现的拟人实验主体，放入 Roels & Corbett (2024) 的 Meeting Game：

1. **Task 1 行为发现**：不同协调规则 × 信息结构下，agent 每轮选择 PRODUCE 或 COORDINATE；
2. **Task 2 参数估计**：用 Logit 估计亲社会权重 α 与选择敏感度 λ；
3. **Task 3 调度优化**：把参数化的行为 agent 放入仿真器，优化上层协调机制 `(K, m, M, I, ρ)`。

## 从哪里开始读

| 文件 | 内容 |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | 总计划、各 Phase 步骤与进度 |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | 每个设计选择的理由 |
| [`docs/项目交接_HANDOFF.md`](docs/项目交接_HANDOFF.md) | 项目背景、评审意见、禁忌清单 |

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

## 环境

使用 [uv](https://docs.astral.sh/uv/) 管理 Python 环境：

```bash
uv sync
uv run pytest
```

调用 LLM 需要在根目录建 `.env`（参考 `.env.example`），该文件不进 git。

## 运行首个正式批次

Phase 1.6 的 03 批使用 GPT-6 Luna / en_v1 / low，四个条件各 30 局。启动命令和输出路径见 [批次 03 手动运行](docs/phase1/prompt-design.md#6-批次-03-手动运行)。其他实验按 [总计划](docs/PLAN.md) 选做。
