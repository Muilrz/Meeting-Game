# 2026 年 12 月 25 日正式实验档案

## 从问题找到数据

| 研究问题 | 设计与记录 | 报告和估计结果 |
|---|---|---|
| 公开信息下，调整门槛与强调团队目标哪个更有效？ | [实验方案](ALPHA_K2_FORMAL.md) · [公开配置](../configs/or4ai_formal_public.yaml) · [270 局](../data/raw/or4ai_formal_public_v1/) | [公开组报告](../results/or4ai_formal_public_v1/REPORT.md) · [产出对比](../results/or4ai_formal_public_v1/contrasts.csv) · [参数区间](../results/or4ai_formal_public_v1/alpha_intervals.csv) |
| 改变信息条件后，目标提示、投票分歧和产出如何变化？ | [私有配置](../configs/or4ai_formal_private.yaml) · [新增 180 局](../data/raw/or4ai_formal_private_v1/) · [私有六组](../results/or4ai_information/private_cells.csv) | [配对报告](../results/or4ai_information/REPORT.md) · [总图](../results/or4ai_information/overview.png) · [行为差值](../results/or4ai_information/behavior_contrasts.csv) · [参数区间](../results/or4ai_information/current_estimates.csv) |
| 中性组能否复现历史结果？ | [批次 03 配置](../configs/main_luna_en_v1.yaml) · [历史 120 局](../data/raw/phase1_6_batch03_luna_en_v1/) | [同口径复现](../results/or4ai_information/neutral_replication.csv) · [信息差距变化](../results/or4ai_information/neutral_gap.csv) · [原始与匹配选票](../results/or4ai_information/neutral_votes.csv) |

**样本去重**　公开 9 组与私有 6 组各跑 30 局，共 450 局、25,785 团队轮、88,848 张有效票。公开报告含 53,228 票。信息比较只取公开一票与全票的 180 局，加私有 180 局，共 71,276 票。公开两票制的 90 局没有对应的私有组。两份报告共用公开一票与全票的数据，不能把 270 与 360 相加。

**匹配方法**　正式批次共用种子 30000 和路径编号 0–29。以路径为重抽单位，路径 4 只有强制生产轮。批次 03 使用独立的种子 10000。目标间比较按信息与门槛共享未来策略，跨批比较各自仅使用中性投票估计未来策略。参数报告遵循 [D-021](DECISIONS.md#d-021-参数比较与报告规范)。[中性提示](../prompts/en_v1.yaml)、[自利目标](../prompts/en_v1_self.yaml)、[团队目标](../prompts/en_v1_team.yaml)一并保留。

**档案边界**　[45 局试跑草案](ALPHA_K2_PILOT.md)只做过脚本检查。正式实验保留每张票的原始理由，没有插入额外问题。[16 票追问预试](../supplements/posthoc_pilot/)单列为方法补充，使用历史样本。尚未实施的单轮利益冲突题、跨模型验证和调度实测见[路线](OR4AI.md)。

## 离线复算

在仓库根目录使用 Python 3.12 和 uv。下列步骤不发送模型请求。已有结果表可以直接查看。完整复算会更新本地相应结果文件，绘图需有微软雅黑、思源黑体对应的 Noto Sans CJK SC、苹方或黑体之一。

```bash
uv sync --frozen
uv run pytest -q tests supplements/posthoc_pilot

# 公开九组，含两票制
uv run python scripts/check_formal_public.py
uv run python scripts/estimate_formal_alpha.py --reps 400
uv run python scripts/compare_neutral_public.py

# 信息对照与历史复核，顺序执行
uv run python scripts/check_information.py
uv run python scripts/estimate_information.py --historical --reps 400 --workers 3
uv run python scripts/estimate_information.py --reps 400 --workers 3
uv run python scripts/diagnose_information.py
uv run python scripts/compare_neutral_votes.py
uv run python scripts/plot_information.py
```

- [公开审计](../scripts/check_formal_public.py)从外生路径和原始票重放每一轮，生成逐局表、九组汇总、主对比与[本人无积压且队友有积压的选票统计](../results/or4ai_formal_public_v1/no_own_peer_issues.csv)。[公开参数估计](../scripts/estimate_formal_alpha.py)包括两票单列、三门槛合并、网格敏感性、五折留出和路径重抽。
- [配对审计](../scripts/check_information.py)核对可见历史、强制生产、投票与产出，生成 10,000 次配对重抽区间。[参数估计](../scripts/estimate_information.py)调用[动态规划程序](../claude_analysis/behavior_dp.py)，400 次重抽均重估两个阶段。[回归测试](../tests/test_information.py)比较压缩状态和完整状态解，并检查隐藏队友状态不会进入私有投票估计。
- [公开中性复核](../scripts/compare_neutral_public.py)生成[早期公开对照](../results/or4ai_formal_public_v1/neutral_matched.csv)。最终跨批结果以信息对照报告为准。两者对公开组的点估计一致，重抽种子不同，区间端点略有差异。
- [诊断](../scripts/diagnose_information.py)复算[状态重叠](../results/or4ai_information/state_overlap.csv)、[路径敏感性与符号检验](../results/or4ai_information/path_sensitivity.csv)和[留出预测](../results/or4ai_information/prediction.csv)。[中性组脚本](../scripts/compare_neutral_votes.py)复核旧批日志和跨批投票差异。[绘图脚本](../scripts/plot_information.py)只读取结果表。

## 数据与运行记录

每个 JSONL 文件是一局，路径按门槛、信息、提示版本和局号组织。依次记录开局、每人当轮请求与回答、投票结果及产出、结局。正式批次的发布副本把 `spec.output_dir` 统一为 `data/raw`，把服务端 `response_id` 替换为带前缀的 SHA-256 摘要以保留查重能力。原始提示、模型回答、投票、冲击、时序和用量保留。

正式实验由[运行入口](../scripts/run_experiment.py)按条件交错调度。[用量记录](../src/meeting_game/usage.py)以配置单价估算费用，公开与私有批次分别设置 25 和 15 美元的暂停线，实际估算约 9.19 和 5.82 美元。以服务端账单为准。[私有用量汇总](../results/or4ai_information/usage_private.json)来自当次运行。仓库不包含本机密钥、请求缓存和逐笔计费台账。离线脚本在缺少本地台账时跳过台账交叉核验，其他统计可独立复算。
