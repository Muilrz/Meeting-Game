# Prompt 与 LLM 实验框架设计（Phase 1.4）

> 本页记录批次 03 的中性基线。后续 [目标干预](../OR4AI.md) 使用独立模板，[事后追问](../POSTHOC.md) 在局外执行，不改写原始观察或记忆窗口。

> 模板：`prompts/en_v1.yaml`、`en_v2.yaml`、`en_v3.yaml`、`zh_v1.yaml`（中间档，03 用 en_v1，其余可选）；`en_v1_vague.yaml`、`en_v1_precise.yaml`（描述具体度对照）；`quiz.yaml`
> 代码：`src/meeting_game/prompting.py`（观察与渲染）、`llm.py`（调用层）、`runner.py`（跑局、日志、读日志、理解检查）；命令行 `scripts/run_experiment.py`；正式运行配置 `configs/main_luna_en_v1.yaml`
> **实际渲染出的全文见 [prompt-samples.md](prompt-samples.md)**（由 `scripts/render_prompt_samples.py` 生成）。
> 状态：2026-12-05。首个正式批次 03 使用 en_v1 / Luna / low，由用户手动启动（D-017）。

---

## 1. 中性原则怎么落实（D-007、D-013）

| 告诉 agent 的（任务机制） | 不告诉的 |
|---|---|
| 团队人数；两种行动 PRODUCE / COORDINATE | **按什么计分**：不说「得分 = 自己的产出」，也不显示累计总产出 |
| 聚合规则（PC：至少一人选 C 就开会；PP：所有人都选 C 才开会） | 任何「目标」：不说「尽量多产出」「为团队着想」 |
| 开会的后果：占整轮、所有人本轮无产出、所有人的 issue 清零 | 团队福利、团队总产出的概念 |
| 生产的后果：issue 越多产出越低（具体程度按档位，见 §2） | 最优策略、阈值、何时「应该」开会 |
| issue 多久出现一次、项目何时结束（具体程度按档位） | 延续价值、期望值、折现后的收益（预实验的问题所在，D-001） |
| 第一轮和会议后一轮不能开会 | 他人的行动（投票） |
| 自己能看到哪些信息 | 局长；个性 / persona 设定 |

- 不告知计分规则，是为了让 agent 在个人产出与团队产出之间**自发地**取舍；α 测的就是这个自发权重。理性均衡（只看自己产出）和社会最优仍在后台计算，作为两端参照（D-013）。
- 测试中对全部版本 × 档位 × 条件的渲染结果做**措辞检查**：出现 welfare、optimal、maximize、should、best、cost、benefit、goal、cooperate、fair、score、payoff、reward、incentive、points，以及中文「福利、最优、最大化、应该、合作、目标、成本、收益、得分、奖励、报酬」等词即失败。

## 2. 描述具体度三档（D-016）

只有三句话不同：issue 对产出的影响、issue 多久出现一次、项目何时结束。规则、信息说明、每轮消息、输出格式三档完全相同。

| 档 | 产出 | issue 频率 | 项目结束 | 版本 | 用途 |
|---|---|---|---|---|---|
| 模糊 | issue 会降低产出 | 时不时出现 | 某时结束，没人事先知道 | `en_v1_vague` | 对照 |
| **中间** | issue 越多产出越低，每多一个都会再降 | 平均大约每工作 10 轮出现 1 个 | 每轮结束后有很小的可能结束，可能持续很多轮 | `en_v1`、`en_v2`、`en_v3`、`zh_v1` | 03 及可选措辞／语言版本 |
| 精确 | 1、0.5、0.25、0.125，此后每多一个乘以 0.5 | 每工作一轮 10% | 每轮后 98% 继续、2% 结束 | `en_v1_precise` | 对照 |

- 中间档不给产出表，**具体数字只从经历中来**：历史记录里有自己每轮的实际产出（如有 1 个 issue 时产出 0.5），agent 可以自己归纳，就像真实团队成员不知道「生产函数」，但干着干着就知道 issue 多了产出掉多少。
- 「大约每 10 轮 1 个」由 `round(1/p)` 生成，换参数时自动更新。
- 模板实现：对照档用 `extends: en_v1`，只覆盖 `mechanics` 一节（精确档另加产出表 `output_table`），保证其余文字逐字相同。
- 测试检查：主实验各版本不出现产出表和精确概率；模糊档的三句话里没有任何数字；精确档包含全部数字；三档的每轮消息逐字相同。

## 3. 每轮 agent 看到什么

| | private | public |
|---|---|---|
| 当前轮次、自上次会议以来已工作的轮数 | ✓ | ✓ |
| 自己当前的 issue 数 | ✓ | ✓ |
| 每位成员当前的 issue 数 | | ✓ |
| 最近 10 轮记录：自己的行动、是否开会、自己的实际产出 | ✓ | ✓ |
| 最近 10 轮记录中每位成员当时的 issue 数 | | ✓ |
| 自己到目前为止的总产出 | ✗（像计分板，D-013） | ✗ |
| 「不开会时本轮产出多少」 | ✗（等于告诉产出表，D-016） | ✗ |
| 他人的行动 | ✗ | ✗ |

- 「自上次会议以来已工作的轮数」就是模型中的 τ；还没开过会时改说「自项目开始以来」。
- 每位成员单独调用、互不可见，调用之间没有共享上下文（无状态）；「记忆」完全来自 prompt 里的 10 轮记录（D-008）。
- 每位成员在 public 条件下被称为 "you"，其他人按编号称呼。
- 累计总产出和本轮可得产出仍在后台计算并写入日志，供分析使用，只是不展示给 agent。

## 4. 输出格式

结构化输出（JSON schema，`strict`）：`{"rationale": "一到三句话", "action": "PRODUCE" | "COORDINATE"}`，理由在前、行动在后。

- 用 OpenAI 的 structured outputs，格式由接口保证；仍保留宽松解析作兜底。
- 解析不出行动时最多重试 2 次；仍失败记为 PRODUCE 并标记 `action_valid = false`，分析时可剔除（D-014）。
- 不再要求预实验里的 `belief_beta`、`perceived_conflict` 等字段（D-007）。

## 5. 措辞版本

| 版本 | 说明 |
|---|---|
| en_v1 | 主版本：分节标题、条目式 |
| en_v2 | 同样信息，换措辞和顺序（先讲何时开会，再讲会议、工作与 issue） |
| en_v3 | 同样信息，紧凑叙述体，称呼 "person" 而不是 "member" |
| zh_v1 | en_v1 的中文版；行动标签保留英文以便统一解析 |

四个版本都是中间档。措辞版本检验「换个说法结论是否不变」，具体度三档检验「说得多具体结论是否不变」，二者是两个独立的稳健性维度。

## 6. 批次 03 手动运行

在 Meeting-Game 仓库根目录执行。根目录 `.env` 提供 `OPENAI_API_KEY`。03 覆盖四个条件，每条件 30 局，初始请求并发 32。

```powershell
uv run --locked python scripts/run_experiment.py --config configs/main_luna_en_v1.yaml
uv run --locked python scripts/run_experiment.py --config configs/main_luna_en_v1.yaml --yes
```

第一条打印估算，第二条启动真实调用。2026-12-05 本机的 uv 依赖下载超时，可在同一个终端用已验证的本地 Python 环境执行：

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
& 'D:/Work/Python/python.exe' scripts/run_experiment.py --config configs/main_luna_en_v1.yaml
& 'D:/Work/Python/python.exe' scripts/run_experiment.py --config configs/main_luna_en_v1.yaml --yes
```

本机离线验证已完成 120 局。按选定种子、85% 的轮次需要询问 agent 和脚本的单次 token 假设，03 约为 29,145 次对局请求、$12.82。正式日志存入 `data/raw/phase1_6_batch03_luna_en_v1/`。如中断，用同一配置重跑，已完成的对局会跳过。启动时及每隔约 15 秒，终端会显示已保存局数和本次进程已处理轮数。已保存局数包含前次运行完成的局，本次轮数只统计当前进程。

### 在 VS Code、Jupyter 或 Spyder 中运行

VS Code 打开本仓库，使用「终端 → 新建终端」执行上面的 PowerShell 命令，进度会显示在集成终端。

在 Jupyter 或 Spyder 控制台使用下面的代码，会启动独立 Python 进程并逐行显示进度。`--yes` 开始真实调用，换成 `--dry-run` 则运行离线演练。

```python
import os
from pathlib import Path
import subprocess

repo = Path(r"C:\Users\Muil\Desktop\小黎\meeting-game\Meeting-Game")
command = [
    r"D:\Work\Python\python.exe",
    "-u", "scripts/run_experiment.py",
    "--config", "configs/main_luna_en_v1.yaml", "--yes",
]
env = {**os.environ, "PYTHONPATH": str(repo / "src"), "PYTHONIOENCODING": "utf-8"}
with subprocess.Popen(command, cwd=repo, env=env, stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT, text=True, encoding="utf-8") as process:
    try:
        for line in process.stdout:
            print(line, end="", flush=True)
    except KeyboardInterrupt:
        process.terminate()
        raise
    if process.wait():
        raise RuntimeError(f"实验进程退出码为 {process.returncode}")
```

### 运行机制

- **τ = 0 的轮不问 agent**（D-014）：规则不允许开会，投票不起作用。直接按生产处理，历史记录中显示「— (no meeting possible)」。约省 15% 的调用。
- **调用编号**：`run/条件/prompt 版本/局/轮/成员`，全局唯一。磁盘缓存按编号存储，中断后重跑不重复付费；改了 prompt 后缓存自动失效。两个 agent 即使 prompt 完全相同也是独立采样。
- **日志**：每局一个 JSONL 文件（`data/raw/<run>/<条件>/<版本>/ep0007.jsonl`），记录系统提示、每次调用的完整用户消息与原始回答、解析结果、token 用量（含缓存与推理 token）、模型返回的版本号、延迟；整局完成后才落盘，已完成的局在重跑时跳过。
- **OpenAI 调用**：Responses API，`store=false`（OpenAI 不保留对话）；`reasoning.effort` 按配置；同一系统提示共用缓存键以降低输入费用；限流、超时、服务端错误自动指数退避重试。
- **花钱前的确认**：`run_experiment.py` 默认只打印预计调用次数和费用，加 `--yes` 才真正调用；`--dry-run` 用脚本化 agent 走完整流程、不联网。

## 7. 理解检查题（可选诊断，D-017）

`prompts/quiz.yaml` 共 9 题，**都不考具体数字**，三个档位通用：

| 题 | 考什么 |
|---|---|
| one_vote | 一人投 C 时会怎样（PC 与 PP 答案不同） |
| all_votes | 全体投 C |
| meeting_output | 开会当轮的产出 |
| meeting_issues | 开会对 issue 的影响 |
| more_issues_output | 再多一个 issue，产出会怎样 |
| no_meeting_after_meeting | 会议后一轮能否开会 |
| new_issue_when | 什么时候会新增 issue |
| project_end | 项目什么时候结束 |
| see_others | 能否看到他人 issue（public 与 private 答案不同） |

批次 03 设为 `quiz_repeats: 0`。如后续需要单独诊断，可使用相同系统提示重复提问，按题和条件汇总正确率。

## 8. 研究记录

1. 中间档的三句话（见 prompt-samples.md §1）措辞是否合适，尤其「平均大约每工作 10 轮出现 1 个」和「每轮结束后有很小的可能项目结束，可能持续很多轮」。
2. D-013、D-016 改的是答辩中被追问的 prompt 设计核心，需告知导师。
3. 03 使用 API 模型 ID `gpt-6-luna`。后续选做跨模型批次时，记录该批次实际使用的模型 ID。
