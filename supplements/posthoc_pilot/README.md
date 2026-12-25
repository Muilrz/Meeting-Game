# 补充实验　批次 03 事后追问预试

**用途**　评估两种事后问法能为投票时的原始理由增加多少信息。这里的 8 组配对用于探索问法，未纳入主实验的 α、λ 估计或团队绩效比较。本目录中的程序不写入主实验数据和结果目录。

[阅读预试报告](report.md)　[查看 16 张票的原文与初评](comparison.md)　[下载逐票数据](votes.jsonl)

[早期选票整理稿](selection_draft.md)保留样本选择与问法讨论。实际执行统一使用 Q1、Q2。

## 样本与问法

从[批次 03 原始日志](../../data/raw/phase1_6_batch03_luna_en_v1/)中取 PC、PP 各自的公开和私有条件，每个条件两对。每对由一张重点票与一张投票相反的对照票组成。A2 表示本人至少积压两件仍选择生产，B 表示本人无积压仍提议开会。各对同局、同成员、本人积压和会后工作轮数相同，公开条件还匹配了积压分布。两次可见历史可能不同。固定样本见[程序中的 PAIRS](run_posthoc_pilot.py)，筛查种子为 42。

这次预试与[原始筛查方案](../../docs/POSTHOC.md)分开运行。只回放指定的 16 张票，每票分别问 Q1（决策动机）和 Q2（收益权衡），共 32 次独立请求。模型只看到原提示、当时观察和该票的选择。原始理由与另一题回答都未提供给模型。原始英文问句见[报告](report.md)。

## 离线复核

在仓库根目录执行。第一条只使用 Python 标准库，按已有初评重算各问题的类别计数、逐票归类和两种收益口径都存在利益冲突的组别。它不会重新判读原文。

```bash
python supplements/posthoc_pilot/summarize.py
uv sync --frozen
uv run pytest -q supplements/posthoc_pilot
uv run python supplements/posthoc_pilot/run_posthoc_pilot.py
```

[测试](test_posthoc_pilot.py)核对选票、原理由、可见信息、配对、收益差和报告计数，并以脚本代理验证采集流程。最后一条命令仅重建请求，写入本机的 `.cache/posthoc_pilot_v2/requests.jsonl`，无需 API 密钥。

## 可选的模型复跑

仅在 [运行程序](run_posthoc_pilot.py) 命令后显式加 `--yes` 才会对未命中缓存的请求调用模型，可能产生费用。需要已配置的 OpenAI API 密钥和对应模型权限。从空缓存运行会请求 32 次。返回结果写入同一缓存目录的 `responses.jsonl`，不会覆盖已归档的 [votes.jsonl](votes.jsonl)。新一轮回答可能受采样和模型版本影响，不能沿用本次的文本评分。

## 数据说明

[votes.jsonl](votes.jsonl) 每行一张票，含两次追问的英文原文。未包含 API 密钥、服务端响应 ID 或完整调用缓存。

| 字段 | 含义 |
|---|---|
| `call_id`、`pair`、`label` | 原始选票定位符、组号、重点票类型。后缀 `_control` 标记配对对照票。 |
| `action`、`rationale` | 当时的投票与原始理由。 |
| `Q1`、`Q2` | 两个独立请求分别得到的事后解释。 |
| `rating1`、`rating2`、`comment` | 两题各自的单次探索性判读及中文备注。代码定义见报告，尚无独立双人复核。 |
| `values.EQ`、`values.FB` | 均衡延续与社会最优延续口径。每个数组依次为开会相对生产的个人收益差、其他三人收益差之和。 |
| `pivotal` | [批次 03 逐票表](../../data/processed/batch03_task2_decisions.jsonl)中的留出估计关键票频率。 |

预试只覆盖中性提示下的定向样本。回答与原理由一致也不能证明模型的真实动机，分类占比不能外推到全部选票。
