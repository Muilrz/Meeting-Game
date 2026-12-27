# 数据字典与证据索引

## 三项任务与证据来源

| 技术报告 | 研究对象 | 证据位置 |
|---|---|---|
| 任务一　行为发现 | 利益冲突中的关键票 | [关键票](../results/formal_synthesis/pivotal.csv) · [实例日志](../data/raw/or4ai_formal_public_v1/PP-public/en_v1/ep0002.jsonl) |
| 任务二　结构建模 | 两阶段估计、按整条路径留出 | [参数和区间](../results/or4ai_information/current_estimates.csv) · [预测损失](../results/formal_synthesis/prediction.csv) · [独立分配](../results/supplement/choice_counts.csv) |
| 任务三　机制设计 | 门槛、目标、会议时机与状态切换 | [条件汇总](../results/formal_synthesis/cells.csv) · [配对对照](../results/formal_synthesis/contrasts.csv) · [决策损失](../results/formal_synthesis/states.csv) · [调度](../results/formal_synthesis/policies.csv) · [均衡](../results/or4ai_story/rational.csv) |

开篇实例为公开中性全票组的路径 2、第 27 轮。日志中 period=27、tau=10、issues=[1,0,0,2]，四票全赞成。第二和第三名成员的编号为 1 和 2。沿用 formal_synthesis.pivotal 的收益估计，用 response(fit, 4) 计算投票响应，按该状态索引提取个人收益差与团队收益差。对两名无积压成员，各自的个人收益差为 −1.10741，其余三人合计为 +4.32980，团队为 +3.22238。三项均按未舍入值计算。同一轮可能产生多张关键票。

## 跨批关键票与调度复核

[补充分析](SUPPLEMENT.md)说明独立分配、参数恢复、跨批投票及模型敏感性。新增表格见 [results/review/](../results/review/)，在已安装依赖的项目根目录运行 `python scripts/review_checks.py --verify`。

| 表 | 字段与解读 |
|---|---|
| batch03_public_rounds.csv | 历史批次公开中性一票和全票的 3,752 个可投票轮。k、path、period、tau 定位轮次，x0 至 x3 为轮首积压，y0 至 y3 为同轮选票。仅用于历史复核 |
| pivotal_batches.csv | formal_pooled 固定正式批次按门槛、三目标共用的策略。within_neutral 按批次和门槛分别拟合中性策略。区间按整局重抽，未跨批配对 |
| bridge_coef.csv | 公开中性结构模型。b1、b4 由一票与全票联合估计，b2 单独校准。sensitivity 为 λ，peer 为 β，alpha 为 β/λ |
| policy_bridge.csv | empirical 与 structural 分别来自经验与结构投票响应。K1、K2、K4、state、time 是每轮期望产出。增量使用同行 K2 为基准 |

## 从一条日志读起

对应原始路径例子为 data/raw/or4ai_formal_private_k2_v1/K2-private/en_v1/ep0000.jsonl。每行一个 JSON 对象。公开目录为 or4ai_formal_public_v1，私有一票和全票为 or4ai_formal_private_v1。en_v1_self、en_v1、en_v1_team 依次为 S、N、T。PC、K2、PP 分别表示一、二、四票。文件序号 0000 至 0029 是配对单位。

| type | 内容 | 复核重点 |
|---|---|---|
| episode_start | spec，episode，seed，length，system_prompts | 成员数量、规则、提示、局长和路径身份 |
| call | member，period，issues，user_prompt，action，response_text，parse_ok，action_valid | 成员编号从 0 开始。issues 记录全局积压，私有组的 user_prompt 只展示本人积压。按提示核对输入与选票 |
| round | period，tau，forced，issues，votes，outcome，payoffs，welfare，arrivals | 按票重建行动。强制生产轮的选票字段为占位值，统计投票时筛选 forced 为 false 的轮次 |
| episode_end | periods，team_output | 总轮数与各轮 welfare 之和 |

生产轮按轮首积压计算收入，轮末加入新问题。协调当轮产出和新增问题均为零。选票字段 true 为赞成，outcome 的 C 为协调。路径 4 仅有首轮，计入产出。其余 29 条路径提供投票机会。同编号路径共用外生冲击，各条件的实际积压随行动演化。

## 结果表

以下六表位于 results/formal_synthesis/。scripts/formal_synthesis.py --verify 重新生成内存中的数据并比对归档。各表使用 info、k、goal 组合定位处理条件。

| 文件 | 单位及关键列 |
|---|---|
| cells.csv | 每行一个条件。output 为每轮团队产出。efficiency 为该条件下总产出与最优策略在相同路径总产出之比。yes_rate 以有效票为分母。meet_rate 以所有轮次为分母。votes_in_meetings 为通过的赞成票占全部赞成票之比 |
| contrasts.csv | metric=output 表示前者减后者，loss_reduction 表示后者损失减前者损失。early_loss 和 miss_loss 的单独差值按标签顺序。weight=rounds 时先合计再除总轮数，episodes 时先求各局均值再等权 |
| pivotal.csv | 只含公开信息，n 为事后关键票且有利益冲突的机会数，yes 为赞成数，paths 为至少出现一次该机会的路径数。固定拟合延续策略后重抽路径 |
| states.csv | 公开中性两票的状态，四人积压降序排列。loss 是该状态下累计的决策损失，loss_share 分母为该组的全部决策损失 |
| prediction.csv | 中性一票与全票，按路径五折留出。heldout 为测试票数。full 与 self 分别为含队友和仅含本人收益的每票负对数似然，win 为改进的折数 |
| policies.csv | 冻结公开中性投票反应后的模型期望，minus_K2 在模型内比较。central 表示集中决策，上层可直接决定是否开会 |

`results/supplement/` 由 `scripts/supplement.py` 生成。路径差值和分项损失均按前者减后者计算。

| 文件 | 如何使用 |
|---|---|
| paths.csv | 540 行，path 跨条件配对。output、loss 均是全局累计值。按条件求和后除以 rounds 之和即可重建每轮指标 |
| path_diagnostics.csv | positive、negative、equal 统计逐路径差的符号。leave_one_min/max 表示删除任意一条路径后估计的极值，非置信区间 |
| k2_states.csv | 两种信息 × 三目标的两票制完整状态分解，按组内损失份额排序即可找出主要误差 |
| votes_by_count.csv | 只按可投票轮统计。yes 为同轮赞成票数 0 至 4，needed 为该票数组内最优行动为开会的轮数 |
| choice_counts.csv | 三项单轮独立任务按实际记录核验，eligible 为该行关注的题型，pro_peer 表示选择队友收益较高的次数 |

results/or4ai_information/current_estimates.csv 的 parameter 例如 alpha|private|N，指一票与全票合并的私有中性估计。current_models.csv、heldout.csv 记录各模型与折结果。results/or4ai_formal_public_v1/ 是公开 270 局的补充拟合和敏感性表。results/or4ai_story/rational.csv 是均衡值，value_ratio 与按有限样本路径得到的 efficiency 口径不同。

单轮分配的原始记录位于 `data/raw/or4ai_direct*_v1/`，每种任务对应三个日志文件。题库及编码位于 `results/or4ai_information/preference/`。1,128 次调用均为 direct 任务。主实验的 384 次有成本选择来自 64 个权衡组合，包含选项位置互换和重复测量。

## 算法入口

- src/meeting_game/ 给出收益、到达过程、计票、随机路径、状态转移与理论求解。prompts/ 与 configs/ 保存原始模板和运行条件。
- check_formal_public.audit_episode 按配置和随机路径重建真实输入。story_analysis 的排序状态动态规划评价行动损失。formal_synthesis 汇总 18 个条件的统计结果。
- estimate_information 把第一阶段选择概率转为长期收益差，再做选择模型估计。claude_analysis/behavior_dp.py 计算随机投票下的延续价值和占用概率。common.py 提供通用模型定义。
- 标准检查重建主表和参数点值，完整检查还会复算参数区间与理论基准。公开组细分拟合、描述性辅助表和预算记录供查阅。
