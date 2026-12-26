# 实验设计与数据采集

## 研究条件

四名成员，生产轮每人独立以 0.1 的概率新增一项积压。积压每多 1 个，该成员本轮生产效率再乘 0.5。开会消耗整轮、全员积压清零。每轮结束项目以 0.98 的概率继续。起始轮和会后第一个生产轮不能投票。其余轮每人同时投一票。私有信息只展示自己的积压，公开信息展示所有人的积压，均隐藏队友当轮选择。

每个配置使用相同的 30 条路径，种子基数 30000、编号 0 至 29。gpt-6-luna，low，记忆 10 轮。N 为英文中性模板，S、T 在同一模板上加最大化自身或全队累计产出的目标。条件内配对重抽时以完整路径为单位，四人的票始终共同保留。

| 配置（configs/） | 条件 | 局数 | 票数 |
|---|---|---:|---:|
| or4ai_formal_public.yaml | 公开 1 / 2 / 4 票 × S/N/T | 270 | 53,228 |
| or4ai_formal_private.yaml | 私有 1 / 4 票 × S/N/T | 180 | 35,620 |
| or4ai_formal_private_k2.yaml | 私有 2 票 × S/N/T | 90 | 17,588 |

公开组的主要比较为 R = Y(N,2) − Y(N,1) 和 D = Y(N,2) − Y(T,1)。两者的区间下限均大于零时，联合判据成立。结构参数主分析采用一票和全票的 360 局。各配置内的条件交错运行，跨配置比较可能受服务时段影响。私有两票制对照、决策损失分解和关键票分析归入探索性分析。公开组设计见[实验方案](ALPHA_K2_FORMAL.md)。

## 复现与再次采集

以下命令在[独立复现包](https://github.com/Muilrz/Meeting-Game/archive/refs/heads/replication-540.zip)的解压目录中执行。使用完整仓库时，请按[仓库首页](../README.md)的命令核验。

1. 首选根目录 README.md 的离线模式。它从归档重建真实输入、状态转移和统计结果。重新请求模型只用于开展独立重复研究。
2. 在解压副本中执行以下命令，用脚本代理演练采集。演练离线运行，结果写入 `data/raw/dryrun`。
   
   ```bash
   uv run --frozen python scripts/run_experiment.py --config configs/or4ai_formal_private_k2.yaml --dry-run --episodes 1
   ```
3. 独立采集时，另建解压副本，将该副本的 `data/raw` 移至副本外，确认各 run_id 的输出目录和缓存为空。采集器默认跳过已完成的日志。保留三份原配置的路径和 run_id。先省略 `--yes` 估算调用量，核对模型名、调用权限及服务价格。通过环境变量 `OPENAI_API_KEY` 提供密钥。
4. **以下命令会调用付费模型。** `--yes` 启动采集，`--pause-usd 1` 表示估算用量达到 1 美元时暂停发起新请求。在途请求仍会计费。以下示例使用私有两票组，其他组可替换配置文件。
   
   ```bash
   uv run --frozen python scripts/run_experiment.py --config configs/or4ai_formal_private_k2.yaml --yes --pause-usd 1
   ```
5. 独立采集后，按条件汇总新样本的轮数、产出、投票和状态分布，再比较估计区间。`reproduce.py` 按归档的局数、票数和参数值验证原始实验。重新采样时，同一外生路径保留局长与冲击，投票随模型采样、服务时段和模型版本变化。
6. 单轮分配实验的采集程序为 `scripts/run_direct_v1.py`、`scripts/run_direct_boundary.py` 和 `scripts/run_direct_position.py`。题库、原始输出和编码见[数据字典](DATA_GUIDE.md)。运行 `python reproduce.py quick` 即可核对已有选择记录。
