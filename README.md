# Meeting-Game

硕士学位论文项目：**基于大语言模型多智能体仿真的团队协调博弈与调度机制研究**（南方科技大学 商学院 管理科学与工程）。

**OR4AI 研究问题**　当 AI 成员在未指定目标时已经会权衡队友收益，组织应如何分配协调权限与信息，才能提高团队长期产出？调整规则与进一步强调团队目标，哪一种措施更有效？

在 Roels & Corbett (2024) 的 Meeting Game 中，四名 AI 分别投票决定是否暂停生产、共同清除积压。

1. **Task 1 行为发现**　比较个体投票与团队绩效，在相同积压状态下检验公开信息能否帮助成员选对协调时机。
2. **Task 2 参数识别**　干预事前目标，联合估计队友收益权重 α 与选择敏感度 λ。每局结束后筛查具体选票，独立追问并用新选择验证解释。
3. **Task 3 机制设计**　实测一票、两票和全票制，对比改门槛与改目标的增益。再用实测数据校准动态调度，比较扣除披露成本后的长期产出。

**当前进度**　批次 03 已完成 120 局。新一轮公开信息下的 9 组配置已通过离线试跑。两票制优势、目标干预效果和跨模型稳定性仍待实测。历史 03 可单独筛查，无需重跑原局。

## 从哪里开始读

| 文件 | 内容 |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | 总计划、各 Phase 步骤与进度 |
| [OR4AI 补实验路线](docs/OR4AI.md) | 两项优先实验、分组、比较标准、复现命令与最终交付 |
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

## 环境

使用 [uv](https://docs.astral.sh/uv/) 管理 Python 环境：

```bash
uv sync
uv run pytest
```

调用 LLM 需要在根目录建 `.env`（参考 `.env.example`），该文件不进 git。

## 运行首个正式批次

Phase 1.6 的 03 批使用 GPT-6 Luna / en_v1 / low，四个条件各 30 局。启动命令和输出路径见 [批次 03 手动运行](docs/phase1/prompt-design.md#6-批次-03-手动运行)。其他实验按 [总计划](docs/PLAN.md) 选做。
