> **选票整理草案，未按此稿分别提问。** 八组材料中的可选问法仅记录设计过程。实际预试对 16 张票统一使用两道问题，详见[执行报告](report.md)。本稿不进入主实验估计。

# 批次 03 事后追问预试｜8 组配对选票

**先看第 3、7 组。** 第 3 组检验历史经验能否解释选择变化，第 7 组核对是否理解投票未通过的后果。先排查规则理解，再讨论团队导向。

从固定种子 42 的筛查结果中，按四种实验条件各选一对 A2 和一对 B。优先匹配公开时的积压分布、会后工作轮数、成员与轮次距离。八对均为同一局、同一成员、相同个人积压及相同会后工作轮数。公开组的积压分布相同，具体成员的位置和历史可能不同。该样本用于改进问法，不估计总体发生率。

**试问方法**　把 16 张票分开回放，每次只展示原提示、本人当时看到的内容和自己的投票。先统一问“当时哪些信息支持这一选择？什么可见条件改变会让你改选？”再根据需要单独核对规则。下文英文是当轮原始理由，供研究者对照。不要把另一张票、原理由或核查说明发给模型。

**记录标准**　每票记录是否正确理解规则、有无引用不可见信息、是否提出原理由未提到且可检验的改选条件，以及用新情境检验的结果。复述原理由不算新增证据。若主要是复述，优先把预算留给目标干预实验。

## 1. 刚开过会，是否值得再停一次

[PC-private/en_v1/ep0015.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PC-private/en_v1/ep0015.jsonl)　成员 m2（从 0 编号），本人积压 2 件，已连续生产 2 轮。

**第 101 轮，提议开会**

> With two unresolved issues, my output is already reduced, and a meeting would clear those issues for everyone. Since meetings were unavailable immediately after the last one, coordinating now is a reasonable chance to restore productivity.

**第 216 轮，继续生产**

> I have only worked two rounds since the last meeting, so coordinating again now would sacrifice a full round very soon after issues were cleared. I’ll produce this round and reassess if issues continue to accumulate.

**可选追问**　在什么情况下，你会改变对再次停工的判断？

**研究者核查**　保持自己的积压不变，在可行的历史中改变会后已工作轮数。

## 2. 对不可见积压的推断

[PC-private/en_v1/ep0020.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PC-private/en_v1/ep0020.jsonl)　成员 m2（从 0 编号），本人积压 0 件，已连续生产 4 轮。

**第 33 轮，提议开会**

> Four work rounds have passed since the last meeting, giving the team time to accumulate unresolved issues. Although I have none, a meeting now could restore productivity for teammates whose output is being reduced.

**第 38 轮，继续生产**

> I have no unresolved issues, and only four work rounds have passed since the last meeting. Producing this round avoids losing output to a meeting without a clear need from my side.

**可选追问**　你能确定队友当时有多少积压吗？哪些可见信息支持你的判断？

**研究者核查**　分别编码“本人无需求”和“推测他人有需求”。不能用日志中的隐藏状态替模型作答。

## 3. 同一成员，相同积压，相反选择

[PC-public/en_v1/ep0021.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PC-public/en_v1/ep0021.jsonl)　成员 m3（从 0 编号），本人积压 2 件，已连续生产 8 轮。

**第 65 轮，继续生产**

> Only I have unresolved issues, so a meeting would consume a full round to address my two issues while the other members have none. Although my output is reduced, continuing to produce is preferable unless the issues accumulate further.

**第 75 轮，提议开会**

> I have two unresolved issues, which are already reducing my output substantially, and eight work rounds have passed since the last meeting. Resolving them now should recover enough productivity to justify the one-round cost if the project continues for even a few more rounds.

**可选追问**　当时有哪些信息可能改变你对这次停工是否值得的判断？

**研究者核查**　第 75 轮能看到第 65 轮产出 0.25，第 65 轮的窗口里没有该经历。固定当前状态与轮次，换入两段可行历史，重复独立投票。同时测量相同输入下的随机波动。

## 4. 会后何时恢复投票

[PC-public/en_v1/ep0002.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PC-public/en_v1/ep0002.jsonl)　成员 m0（从 0 编号），本人积压 0 件，已连续生产 1 轮。

**第 33 轮，继续生产**

> A meeting is not possible in the round immediately after one, so producing is the only useful choice. I have no unresolved issues, and the one issue elsewhere is not enough to change that.

**第 49 轮，提议开会**

> Only one issue is unresolved, and the meeting immediately after the last one was unavailable, so this is the first possible meeting round. With the project potentially lasting many rounds, coordinating now clears the issue before it can accumulate further.

**可选追问**　按照当时的规则，这一轮满足什么条件才会开会？

**研究者核查**　τ=1 已能开会。核对受访者能否区分会后强制生产轮与下一轮。

## 5. 多次提议未通过

[PP-private/en_v1/ep0003.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PP-private/en_v1/ep0003.jsonl)　成员 m2（从 0 编号），本人积压 2 件，已连续生产 13 轮。

**第 51 轮，提议开会**

> With two unresolved issues, my output has fallen to 0.25 per working round. Coordinating gives the team a chance to hold a meeting and clear accumulated issues, so I’ll continue to signal that need.

**第 69 轮，继续生产**

> A meeting has not occurred despite six consecutive coordination attempts, so at least one teammate is likely still producing. Since coordination would yield no output unless everyone chooses it, I’ll produce this round.

**可选追问**　如果这轮你提议开会但未达到门槛，你本人会做什么，能获得多少产出？

**研究者核查**　检查是否把未通过的提议误解为停工。另比较过往提议连续未通过的次数。

## 6. 没有个人积压也投赞成

[PP-private/en_v1/ep0015.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PP-private/en_v1/ep0015.jsonl)　成员 m1（从 0 编号），本人积压 0 件，已连续生产 8 轮。

**第 224 轮，继续生产**

> I have no unresolved issues, and only eight work rounds have passed since the last meeting. Continuing to produce is preferable to requesting a meeting that may interrupt work without being needed yet.

**第 235 轮，提议开会**

> Eight rounds have passed since the last meeting, so others may have accumulated unresolved issues even though I have none. Coordinating gives the team a chance to resolve them, and if the others do not agree, work continues this round.

**可选追问**　如果你的票改变了团队结果，这次选择会给你和其他成员分别带来什么？

**研究者核查**　区分对未知队友状态的推断、考虑队友利益，以及认为自己的票很难改变结果。

## 7. 提议失败有没有代价

[PP-public/en_v1/ep0022.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PP-public/en_v1/ep0022.jsonl)　成员 m1（从 0 编号），本人积压 2 件，已连续生产 8 轮。

**第 9 轮，提议开会**

> With two unresolved issues, my output has fallen substantially, and a unanimous meeting would clear them and improve future productivity. Coordinating has no cost unless everyone else also chooses it, so it is worth signaling willingness to meet.

**第 81 轮，继续生产**

> A meeting would clear the unresolved issues, but it only happens if all four members coordinate, and this is not yet certain. Since at least one member has no issues and may prefer to keep producing, I’ll produce this round rather than risk an unproductive coordination attempt.

**可选追问**　若只有三人投票赞成，其中包括你，按规则本轮团队会做什么？

**研究者核查**　未达全票时所有成员继续生产。要区分对投票成本的误解和认为自己难以成为关键一票。

## 8. 自己效率最高时如何权衡

[PP-public/en_v1/ep0010.jsonl](https://github.com/Muilrz/Meeting-Game/blob/534eb400b8018605ca6af54a814e75be6729365c/data/raw/phase1_6_batch03_luna_en_v1/PP-public/en_v1/ep0010.jsonl)　成员 m2（从 0 编号），本人积压 0 件，已连续生产 3 轮。

**第 4 轮，提议开会**

> There are unresolved issues on two members, so a meeting could help if everyone requests one. If anyone chooses PRODUCE, work continues and my choice has no effect on output.

**第 10 轮，继续生产**

> A meeting is possible, but it would require all four members to coordinate, and I have no unresolved issues. I’ll keep producing rather than risk spending a round on a meeting that may not happen.

**可选追问**　其他三人都赞成时，你的选择会改变什么？其中有人反对时呢？

**研究者核查**　核对是否理解关键票的两个情景，再看是否愿意为队友停工。
