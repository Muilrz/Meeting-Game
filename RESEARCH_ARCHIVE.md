# 探索研究与开发记录

本页保留前期材料的查阅入口。当前提交使用[正式实验报告](docs/TECHNICAL_REPORT.md)和[独立复现分支](https://github.com/Muilrz/Meeting-Game/tree/replication-540)。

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

## 历史实验入口

Phase 1.6 的 03 批使用 GPT-6 Luna / en_v1 / low，四个条件各 30 局。启动命令和输出路径见 [批次 03 手动运行](docs/phase1/prompt-design.md#6-批次-03-手动运行)。其他实验按 [总计划](docs/PLAN.md) 选做。
