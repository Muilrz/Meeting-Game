"""Figures for docs/RESEARCH_REPORT.md, drawn from results/or4ai_story/*.csv only."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "results/or4ai_story"
FONTS = ("Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC", "SimHei")
INK, MUTED, GRID = "#1f2933", "#5c6975", "#e4e8ec"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GOALS = {"S": ("自利", ORANGE, "s"), "N": ("中性", BLUE, "o"), "T": ("团队", AQUA, "^")}
RULES = {1: "一票", 2: "两票", 4: "全票"}


def setup():
    names = {f.name for f in font_manager.fontManager.ttflist}
    font = next((f for f in FONTS if f in names), None)
    if font is None:
        raise RuntimeError("Install a Simplified Chinese font, e.g. Noto Sans CJK SC")
    plt.rcParams.update({"font.family": font, "axes.unicode_minus": False, "font.size": 11,
                         "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": INK, "ytick.color": MUTED,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                         "axes.edgecolor": "#b8c0c8", "axes.grid": True, "axes.grid.axis": "y",
                         "grid.color": GRID, "axes.axisbelow": True, "ytick.major.size": 0,
                         "axes.titlelocation": "left", "axes.titleweight": "bold", "axes.titlesize": 12.5})


def save(fig, name):
    fig.savefig(OUT / name, dpi=170, facecolor="white", bbox_inches="tight", pad_inches=.15)
    plt.close(fig)


def rules_and_motives():
    d = pd.read_csv(OUT / "outcomes.csv").query("batch == 'new' and info == 'public'")
    t = pd.read_csv(OUT / "rational.csv").query("info == 'public' and p == .1 and decay == .5")
    q = pd.read_csv(OUT / "quorum.csv").query("info == 'first_best'").iloc[0]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.6, 5), width_ratios=[1.75, 1], gridspec_kw=dict(wspace=.2))
    x = {1: 0, 2: 1, 4: 2}
    a.plot([x[k] for k in x], [100 * t[t.k == k].efficiency.item() for k in x], color=MUTED, lw=1.6,
           ls=(0, (4, 3)), marker="D", ms=6, mfc="white", label="理论：纯自利理性均衡", zorder=2)
    for j, (g, (name, color, mark)) in enumerate(GOALS.items()):
        c = d[d.goal == g].set_index("k").loc[list(x)]
        pos = [i + (j - 1) * .07 for i in range(3)]
        a.errorbar(pos, 100 * c.efficiency, yerr=[100 * (c.efficiency - c.efficiency_low),
                   100 * (c.efficiency_high - c.efficiency)], color=color, marker=mark, ms=8, lw=2,
                   elinewidth=1.4, mec="white", mew=1.2, label=f"实测：{name}目标", zorder=3)
    spread = d.groupby("k").efficiency.agg(lambda v: 100 * (v.max() - v.min()))
    a.set_xticks(range(3), [f"{name}\n目标间最大差 {spread[k]:.1f} 点" for k, name in
                            ((1, "一票即开会"), (2, "两票即开会"), (4, "全票才开会"))])
    a.set_ylabel("占社会最优产出的比例（%）")
    a.set_ylim(78, 102)
    a.set_xlim(-.35, 2.4)
    a.axhline(100, color="#b8c0c8", lw=1)
    a.text(2.38, 100.3, "社会最优", ha="right", color=MUTED, fontsize=10)
    a.set_title("A  两票制下，成员目标几乎不再影响产出")
    a.legend(frameon=False, loc="lower left", fontsize=10.5)
    s = [q[f"need_hit_ge{j}"] for j in range(1, 5)] + [0]
    share = [100 * (s[i] - s[i + 1]) for i in range(4)]
    b.bar(range(1, 5), share, width=.55, color=BLUE)
    for i, v in enumerate(share, 1):
        b.text(i, v + 1.5, f"{v:.1f}%", ha="center")
    b.set_xticks(range(1, 5), [f"{i} 人" for i in range(1, 5)])
    b.set_ylim(0, 100)
    b.set_xlabel("开会当时有积压的成员数")
    b.set_ylabel("占最优会议的比例（%）")
    b.set_title("B  最优会议通常只有两人受影响")
    save(fig, "fig1_rules_and_motives.png")


def losses():
    d = pd.read_csv(OUT / "outcomes.csv").query("batch == 'new' and info == 'public'")
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 4.1), sharey=True, gridspec_kw=dict(wspace=.08))
    for ax, k in zip(axes, RULES):
        c = d[d.k == k].set_index("goal").loc[list(GOALS)]
        ax.bar(range(3), c.early_loss, width=.5, color=ORANGE, edgecolor="white", lw=1.5, label="会开早了")
        ax.bar(range(3), c.miss_loss, width=.5, bottom=c.early_loss, color=BLUE, edgecolor="white", lw=1.5,
               label="该开没开")
        for i, v in enumerate(c.early_loss + c.miss_loss):
            ax.text(i, v + .01, f"{v:.3f}", ha="center")
        ax.set_xticks(range(3), [v[0] + "目标" for v in GOALS.values()])
        ax.set_title(f"{RULES[k]}制")
        ax.set_ylim(0, .62)
    axes[0].set_ylabel("每轮决策损失（产出单位）")
    axes[0].legend(frameon=False, loc="upper left")
    save(fig, "fig2_losses.png")


def helping():
    d = pd.read_csv(OUT / "dose.csv").query("batch == 'new' and k == 4")
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 4.2), sharey=True, gridspec_kw=dict(wspace=.08))
    for ax, (g, (name, *_)) in zip(axes, GOALS.items()):
        for info, color, mark, label in (("private", ORANGE, "s", "看不到队友积压"), ("public", BLUE, "o", "看得到队友积压")):
            c = d[(d.goal == g) & (d["info"] == info)]
            ax.errorbar(c.peers_with_issues, 100 * c.estimate, yerr=[100 * (c.estimate - c.low), 100 * (c.high - c.estimate)],
                        color=color, marker=mark, ms=8, lw=2, elinewidth=1.4, mec="white", mew=1.2, label=label)
        ax.set_xticks([1, 2, 3], ["1 人", "2 人", "3 人"])
        ax.set_xlim(.75, 3.25)
        ax.set_ylim(-2, 85)
        ax.set_title(f"{name}目标")
        ax.set_xlabel("有积压的队友数")
    axes[0].set_ylabel("自己没有积压时投票开会的比例（%）")
    axes[0].legend(frameon=False, loc="upper left")
    save(fig, "fig3_helping.png")


if __name__ == "__main__":
    setup()
    rules_and_motives()
    losses()
    helping()
