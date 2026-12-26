# 2026 年 12 月 25 日正式实验档案

## 12 月 26 日补测与合并口径

沿用原有模型、提示、种子及路径，仅新增[私有两票配置](../configs/or4ai_formal_private_k2.yaml)下的[90 局](../data/raw/or4ai_formal_private_k2_v1/)。三种目标交错运行，每组 30 局、1,719 轮。新增 17,588 张有效票，未见无效票、解析失败、重复响应或模型名不符。[用量记录](../results/formal_synthesis/usage_private_k2.json)按配置单价估计约 2.89 美元。合并为 540 局、30,942 轮、106,436 张有效票。

下表为每轮团队产出差和 95% 配对区间。以路径为单位重抽 10,000 次，各条件共享重抽序列。两票补测与此前的实验分时段运行，比较属于探索性分析，未作多重比较校正。

| 目标 | 私有两票减一票 | 私有两票减全票 | 两票制公开减私有 |
|---|---:|---:|---:|
| 自利 S | +0.0758 [0.0508, 0.0975] | +0.5158 [0.4417, 0.5670] | +0.0052 [−0.0138, 0.0319] |
| 中性 N | +0.0857 [0.0539, 0.1205] | +0.4103 [0.3313, 0.4907] | +0.0262 [−0.0042, 0.0511] |
| 团队 T | +0.0300 [0.0048, 0.0533] | +0.0930 [0.0612, 0.1208] | +0.0638 [0.0372, 0.0930] |

参见[技术报告](TECHNICAL_REPORT.md)、[18 组汇总](../results/formal_synthesis/cells.csv)和[区间表](../results/formal_synthesis/contrasts.csv)。执行 `uv run python scripts/formal_synthesis.py --verify` 可离线核对。下文保留 12 月 25 日的归档口径，原 360 局一票与全票参数分析未并入两票样本。

## 从问题找到数据

| 研究问题 | 设计与记录 | 报告和估计结果 |
|---|---|---|
| 公开信息下，调整门槛与强调团队目标哪个更有效？ | [实验方案](ALPHA_K2_FORMAL.md) · [公开配置](../configs/or4ai_formal_public.yaml) · [270 局](../data/raw/or4ai_formal_public_v1/) | [公开组报告](../results/or4ai_formal_public_v1/REPORT.md) · [产出对比](../results/or4ai_formal_public_v1/contrasts.csv) · [参数区间](../results/or4ai_formal_public_v1/alpha_intervals.csv) |
| 改变信息条件后，目标提示、投票分歧和产出如何变化？ | [私有配置](../configs/or4ai_formal_private.yaml) · [新增 180 局](../data/raw/or4ai_formal_private_v1/) · [私有六组](../results/or4ai_information/private_cells.csv) | [配对报告](../results/or4ai_information/REPORT.md) · [总图](../results/or4ai_information/overview.png) · [行为差值](../results/or4ai_information/behavior_contrasts.csv) · [参数区间](../results/or4ai_information/current_estimates.csv) |
| 中性组能否复现历史结果？ | [批次 03 配置](../configs/main_luna_en_v1.yaml) · [历史 120 局](../data/raw/phase1_6_batch03_luna_en_v1/) | [同口径复现](../results/or4ai_information/neutral_replication.csv) · [信息差距变化](../results/or4ai_information/neutral_gap.csv) · [原始与匹配选票](../results/or4ai_information/neutral_votes.csv) |

**样本去重**　公开 9 组与私有 6 组各跑 30 局，共 450 局、25,785 团队轮、88,848 张有效票。公开报告含 53,228 票。信息比较只取公开一票与全票的 180 局，加私有 180 局，共 71,276 票。公开两票制的 90 局没有对应的私有组。两份报告共用公开一票与全票的数据，不能把 270 与 360 相加。

**匹配方法**　正式批次共用种子 30000 和路径编号 0–29。以路径为重抽单位，路径 4 只有强制生产轮。批次 03 使用独立的种子 10000。目标间比较按信息与门槛共享未来策略，跨批比较各自仅使用中性投票估计未来策略。参数报告遵循 [D-021](DECISIONS.md#d-021-参数比较与报告规范)。[中性提示](../prompts/en_v1.yaml)、[自利目标](../prompts/en_v1_self.yaml)、[团队目标](../prompts/en_v1_team.yaml)一并保留。

**档案边界**　[45 局试跑草案](ALPHA_K2_PILOT.md)只做过脚本检查。正式实验保留每张票的原始理由，没有插入额外问题。[16 票追问预试](../supplements/posthoc_pilot/)单列为方法补充，使用历史样本。单轮选择的调用次数、模拟批数和动态实验局数分别统计。

## α 的后续检验与复算顺序

下列分析追踪同一问题。开会博弈中能预测投票的 α，能否代表个人直接分配收益时的权衡？每份报告均附程序和结果表。

| 分析 | 数据与输出 |
|---|---|
| [中性组跨批复核](../results/or4ai_information/NEUTRAL_AUDIT.md) | 四格变化分解、延续策略互换、相同输入匹配、逐路径剔除和私有全票条件下的等待时间分段 |
| [样本量与识别](../results/or4ai_information/stability/REPORT.md) | 999 次路径置换、320 批模拟、三个公开门槛的绩效排序 |
| [替代估计](../results/or4ai_information/preference/REPORT.md) | 400 次路径重抽、双向跨批预测、5 个真值各 40 批模拟，以及三个情境的备选题库 |
| [直接选择实验与迁移检验](../results/or4ai_information/preference/direct_v1/REPORT.md) | [个人直接选择 408 次](../data/raw/or4ai_direct_v1/) · [低成本边界 312 次](../data/raw/or4ai_direct_boundary_v1/) · [本人列位置 408 次](../data/raw/or4ai_direct_position_v1/) |

**题库与实际运行**　[完整题库](../results/or4ai_information/preference/choices.jsonl)的 408 题分为三个情境，每个情境 136 题。主实验只取个人直接决定的 136 题，每题独立调用三次。其余两种关键票情境未执行。后续两个检查单独记录，共 720 次。每个实验的三轮均在同一时段，不能解释为跨日重复。

已有下文的正式分析结果后，可按以下顺序离线重建后续输出。直接选择只需最后两条 Python 命令和对应的原始数据、题库及历史投票。运行前应保留结果表副本以便对照。

```bash
uv run python scripts/audit_neutral_shift.py
uv run python scripts/neutral_permutation.py
uv run python scripts/neutral_recovery.py
uv run python scripts/neutral_rule_check.py
uv run python scripts/preference_compare.py --reps 400
uv run python scripts/preference_transfer.py
uv run python scripts/preference_recovery.py
uv run python scripts/analyze_direct_v1.py
uv run python scripts/transfer_direct_v1.py
uv run pytest -q tests/test_direct_v1.py tests/test_preference.py tests/test_information.py
```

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
