# Meeting Game 环境规格（Phase 1.1）

> 代码：`src/meeting_game/`（`rules.py`、`productivity.py`、`arrivals.py`、`episode.py`、`game.py`）；测试：`tests/test_env_*.py`。
> 依据：Roels & Corbett (2024) §3 与 Table 2（`docs-background/参考文献/roels-corbett-2024-…pdf`，下称 R&C）、终版开题报告 §1.4、导师稿 `RuiziMeetingGame0611.pdf`。
> 状态：v1，2026-12-04。

---

## 1. 时序（与 R&C §3 一致）

每一期（period / 轮）按以下顺序进行：

1. **期初状态** `(x, τ)`：`x = (x_1,…,x_n)` 为各成员累积未解决 issue 数，`τ` 为距上次协调的期数。紧接协调期之后的那一期 `τ = 0`。**每局开始时 `x = 0, τ = 0`**（相当于刚开完会）。
2. **表态**：每个成员给出偏好 `a_i ∈ {P, C}`。
3. **聚合**：规则 `A(a, τ) ∈ {P, C}` 决定团队结果 `Y`。
4. **结算**：
   - `Y = P`：成员 i 得产出 `π_i = f_i(x_i)`；本期内新 issue `ξ = (ξ_1,…,ξ_n)` 到达；下一期 `x ← x + ξ`，`τ ← τ + 1`。
   - `Y = C`：所有人产出为 0；没有新 issue；下一期 `x ← 0`，`τ ← 0`。
5. **是否继续**：随机结束，见 §5。

要点：**issue 只在生产期到达**；协调没有额外货币成本，代价就是损失一整期产出（R&C 原设定）。团队福利 `W_t = Σ_i π_i`。

---

## 2. 协调规则

### 2.1 统一形式

所有规则都写成一个参数化形式（导师稿的 `Y_t = C ⇔ [τ_t ≥ m_t ∧ Σ 1{a_i=C} ≥ K_t] ∨ [τ_t ≥ M_t]`，加投票人集合 S）：

```
Y = C  ⇔  τ ≥ 1  ∧  ( [ τ ≥ m  ∧  #{i ∈ S : a_i = C} ≥ K ]  ∨  [ τ ≥ M ] )
```

| 参数 | 含义 | 缺省 |
|---|---|---|
| `S` | 有投票权的成员集合 | 全体 |
| `K` | 需要多少票才协调；`"all"` 表示 S 内全体；`None` 表示投票永远不能触发 | — |
| `m` | 投票触发需要的最小间隔（最小生产周期） | 1 |
| `M` | 达到该间隔强制协调（最大等待周期）；`None` 表示无 | None |

`τ ≥ 1` 是 R&C 的「非平凡性」要求：协调之后必须先生产一期（`A(a, 0) = P`）。

### 2.2 R&C Table 2 的各规则对应

| 规则 | R&C 定义 | 统一形式参数 |
|---|---|---|
| PC | C ⇔ Σ 1[a_i=C] ≥ 1 | K=1 |
| PP | P ⇔ Σ 1[a_i=P] ≥ 1（即全体选 C 才协调） | K="all" |
| HS_j | C ⇔ a_j = C | S={j}, K=1 |
| kSV | C ⇔ Σ_{i∈S} 1[a_i=C] ≥ k | S, K=k |
| FI(T) | C ⇔ τ ≥ T−1 | K=None, M=T−1 |
| PC-Cmin(T) | C ⇔ τ ≥ T−1 且 Σ 1[a_i=C] ≥ 1 | K=1, m=T−1 |
| PP-Cmax(T) | P ⇔ τ < T−1 且 Σ 1[a_i=P] ≥ 1 | K="all", M=T−1 |
| HS_j-Cmin(T) | C ⇔ τ ≥ T−1 且 a_j = C | S={j}, K=1, m=T−1 |
| HS_j-Cmax(T) | P ⇔ τ < T−1 且 a_j = P | S={j}, K=1, M=T−1 |

注意 PP 容易写反：R&C 式 (2) 定义的是「何时生产」。所有规则都满足 R&C 的单调性：更多人选 C、或 τ 更大，都不会把 C 变成 P（测试中逐一验证）。

供 DP 使用的两个辅助接口（1.2 新增）：
- `coordinate_many(votes, tau)`：`coordinate` 的向量化版本，一次计算多个状态的团队结果。测试中对 PC、PP、HS、kSV、FI、PC-Cmin、PP-Cmax 各抽 200 组随机投票和 τ，与 `coordinate` 逐一比对一致；HS 的两种带周期变体未单独比对。
- `tau_relevant`：规则用到的最大 τ 阈值，DP 据此决定 τ 截断到哪里（更大的 τ 下规则行为不变）。没有直接的单元测试，在文献复现测试中被间接使用。

---

## 3. 生产函数 `f_i(x_i)`

都满足 `f_i(0) = v_i > 0`、随 x 不增。

| 名称 | 公式 | 用途 |
|---|---|---|
| `Binary(v, base=0)` | `v` 若 x=0，否则 `base` | R&C Assumption 1(ii)（base=0）与 Appendix B（base>0）；复现文献 |
| `Threshold(v, tolerance)` | `v` 若 x ≤ tolerance，否则 0 | R&C Table 6 中「能容忍若干 issue」的变体 |
| `Linear(v, zero_at)` | `v·max(0, 1 − x/zero_at)` | R&C Table 6 中线性递减的变体 |
| **`Geometric(v, decay)`** | `v·decay^x` | **主实验**（D-002），`decay = 0.5`（D-011 校准） |
| `Tabular(values)` | 查表：`values[min(x, len−1)]` | 任意递减形状；复现 R&C Table 6 的形式：x ≤ θ 时为 `λ·v + (1−λ)·2v(θ+1−x)/(θ+2)`，x > θ 时为 0（1.2 新增） |

参数可以是标量（同质）或长度为 n 的数组（异质）。代码里几何衰减的参数叫 `decay`，避免和 R&C Table 6 里表示容忍度的 θ 混淆；PLAN / DECISIONS 中写作 d（`f = v·d^x`）。

---

## 4. issue 到达

| 名称 | 机制 | 用途 |
|---|---|---|
| `Independent(p)` | 每个生产期，成员 i 独立地以概率 `p_i` 新增 1 个 issue（R&C Assumption 1(i)：每期至多 1 个） | 主实验，`p_i = 0.1`（暂定） |
| `PerfectlyCorrelated(p)` | 每个生产期，以概率 p 所有人同时各新增 1 个 issue | 复现 R&C Table 6 / Proposition 6 |
| `Joint(vectors, probs)` | 任意给定的 0/1 到达向量联合分布 | 复现 R&C Table 6 的不完全相关、不对称情形（1.2 新增） |

每个到达过程都提供 `patterns(n)`，列出全部可能的到达向量及其概率，供 DP 使用（1.2 新增）。

---

## 5. 随机结束与共同随机数

**局长**：第 1 期一定进行；每期结束后以概率 δ 继续。局长 `L` 服从 `P(L = k) = δ^{k−1}(1−δ)`，`E[L] = 1/(1−δ)`；δ = 0.98 时平均 50 期。期望的未折现总产出等于 R&C 的折现价值，所以平稳 DP 可直接作 benchmark。

**共同随机数（D-005）**：每局开始前预先抽好一个 `EpisodeDraw`：
- `length`：局长；
- `uniforms`：形状 `(length, n+1)` 的均匀随机数，第 t 行用于第 t 期（按日历期编号，不按生产期计数）的 issue 到达：前 n 列给独立到达，最后一列给完全相关到达。

同一个 `EpisodeDraw` 用于所有规则、信息条件、prompt 版本和模型：同一期如果是生产期，各条件下到达的 issue 完全相同；如果某条件在该期协调，该期的随机数不被使用。

**种子**：`EpisodeDraw` 由 `(base_seed, episode_index)` 经 `numpy.random.SeedSequence` 生成，可复现。试跑与正式实验使用不同的 `base_seed`（D-009）。

**长局实验**的局长取法在 1.4 定（选项：用更大的 δ，或显式指定局长并如实告知 agent），环境本身支持显式指定局长。

---

## 6. 每期记录（`RoundRecord`）

| 字段 | 含义 |
|---|---|
| `period` | 期序号（从 1 开始） |
| `tau` | 期初 τ |
| `issues` | 期初各成员 issue 数 x |
| `votes` | 各成员表态（True = C） |
| `outcome` | 团队结果（True = C） |
| `payoffs` | 各成员本期产出 π_i |
| `welfare` | 本期团队福利 Σπ_i |
| `arrivals` | 本期新到达 issue（协调期全为 0） |

Phase 1.3 的反事实价值（Δπ、ΔW）和 1.7 的指标都从这些字段事后计算，环境本身不计算 benchmark。

---

## 7. 信息条件（供 1.4 使用，环境不处理）

| 条件 | agent 每期能看到的 |
|---|---|
| private | 自己的 issue 数、自己的产出水平、τ、规则说明、最近 10 期的历史（自己的表态、团队结果、自己的产出） |
| public | private 的全部内容 + 其他成员当前的 issue 数（历史中也含他人 issue 数） |

他人的表态（投票）在两种条件下都不展示，作为 Task 3 信息披露变量 `I` 的候选（D-015）。实际 prompt 内容见 `docs/phase1/prompt-design.md`。
