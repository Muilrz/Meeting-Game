"""Task 1 (independent re-analysis): behaviour of LLM agents in batch 03.

Outputs go to claude_analysis/results/task1/. Run from the repo root:

    uv run python claude_analysis/task1_behavior.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    CELLS,
    DELTA,
    config,
    decisions,
    draws,
    eq_ref,
    fb_ref,
    out_dir,
    rounds_table,
    rule_of,
    save_json,
)
from textcode import THEMES, code  # noqa: E402

from meeting_game.game import play_episode  # noqa: E402

OUT = out_dir("task1")
RNG = np.random.default_rng(20261207)
B = 10000
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
COLORS = {"PC-private": "#1f77b4", "PC-public": "#6baed6", "PP-private": "#d62728", "PP-public": "#fc9272"}


# ----- per-seed count aggregates -------------------------------------------------------


def seed_counts(rt: pd.DataFrame) -> pd.DataFrame:
    """Counts per (cell, episode) from which every ratio metric is built."""
    rt = rt.copy()
    el = rt.eligible
    c = rt.outcome_c
    rt["el_rounds"] = el.astype(int)
    rt["el_members"] = np.where(el, rt.n_members, 0)
    rt["votes_c"] = np.where(el, rt.n_votes_c, 0)
    rt["conv_votes"] = np.where(el & c, rt.n_votes_c, 0)
    rt["initiated"] = (el & (rt.n_votes_c > 0)).astype(int)
    rt["init_success"] = (el & (rt.n_votes_c > 0) & c).astype(int)
    rt["meetings"] = c.astype(int)
    rt["needed"] = rt.need.astype(int)
    rt["missed"] = (rt.need & ~c).astype(int)
    rt["false"] = (c & ~rt.need).astype(int)
    rt["false_loss"] = np.where(c & ~rt.need, -rt.dW_fb, 0.0)
    rt["missed_loss"] = np.where(rt.need & ~c, rt.dW_fb, 0.0)
    rt["repair_meet"] = (c & (rt.total_issues > 0)).astype(int)
    rt["cleared"] = np.where(c, rt.total_issues, 0)
    rt["rounds"] = 1
    cols = ["rounds", "el_rounds", "el_members", "votes_c", "conv_votes", "initiated", "init_success",
            "meetings", "needed", "missed", "false", "false_loss", "missed_loss", "repair_meet", "cleared",
            "arrivals", "total_issues", "welfare"]
    return rt.groupby(["cell", "episode"])[cols].sum()


RATIOS = {
    "welfare_per_round": ("welfare", "rounds"),
    "team_coord_rate": ("meetings", "rounds"),
    "individual_coord_rate": ("votes_c", "el_members"),
    "vote_conversion": ("conv_votes", "votes_c"),
    "initiation_success": ("init_success", "initiated"),
    "false_coord_rate": ("false", "meetings"),
    "missed_coord_rate": ("missed", "needed"),
    "false_coord_loss": ("false_loss", "false"),
    "missed_coord_loss": ("missed_loss", "missed"),
    "repair_precision": ("repair_meet", "meetings"),
    "repair_coverage": ("cleared", "arrivals"),
    "mean_backlog": ("total_issues", "rounds"),
    "efficiency_vs_FB": ("welfare", "fb_welfare"),
}


def ratio_table(counts: pd.DataFrame, idx=None) -> pd.DataFrame:
    """Ratio-of-sums metrics per cell, optionally over a resample of seeds."""
    res = {}
    for cell, g in counts.groupby(level="cell"):
        g = g.droplevel("cell")
        if idx is not None:
            g = g.loc[idx]
        s = g.sum()
        res[cell] = {k: (s[a] / s[b] if s[b] else np.nan) for k, (a, b) in RATIOS.items()}
    return pd.DataFrame(res).T


def contrasts(tab: pd.DataFrame) -> pd.DataFrame:
    """2x2 contrasts (rows = metrics)."""
    t = tab.T
    out = pd.DataFrame(index=t.index)
    for c in CELLS:
        if c in t:
            out[c] = t[c]
    out["rule_PC_minus_PP"] = ((t["PC-private"] - t["PP-private"]) + (t["PC-public"] - t["PP-public"])) / 2
    out["info_public_minus_private"] = ((t["PC-public"] - t["PC-private"]) + (t["PP-public"] - t["PP-private"])) / 2
    out["interaction"] = (t["PC-public"] - t["PC-private"]) - (t["PP-public"] - t["PP-private"])
    out["PC_public_minus_private"] = t["PC-public"] - t["PC-private"]
    out["PP_public_minus_private"] = t["PP-public"] - t["PP-private"]
    return out


def bootstrap_contrasts(counts: pd.DataFrame) -> pd.DataFrame:
    seeds = np.array(sorted(counts.index.get_level_values("episode").unique()))
    point = contrasts(ratio_table(counts))
    keys = ["rule_PC_minus_PP", "info_public_minus_private", "interaction",
            "PC_public_minus_private", "PP_public_minus_private"]
    draws_ = {k: [] for k in keys}
    for _ in range(B):
        idx = RNG.choice(seeds, size=len(seeds), replace=True)
        cb = contrasts(ratio_table(counts, idx))
        for k in keys:
            draws_[k].append(cb[k].to_numpy())
    rows = []
    for k in keys:
        arr = np.array(draws_[k])  # (B, metrics)
        for j, m in enumerate(point.index):
            col = arr[:, j]
            col = col[np.isfinite(col)]
            lo, hi = np.percentile(col, [2.5, 97.5])
            p = 2 * min((col <= 0).mean(), (col >= 0).mean())
            rows.append({"metric": m, "contrast": k, "estimate": point.loc[m, k], "se": col.std(ddof=1),
                         "ci_low": lo, "ci_high": hi, "p_boot": min(1.0, p)})
    return pd.DataFrame(rows)


# ----- benchmarks on the same shocks -----------------------------------------------------


def benchmark_rounds() -> pd.DataFrame:
    """FB and rational equilibria played on the 30 batch-03 draws."""
    from meeting_game.metrics import round_table

    fb = fb_ref()
    ds = draws()
    out = []
    specs = {"FB": (fb, "PC"), "EQ-PC": (eq_ref("PC", "public"), "PC"), "EQ-PP": (eq_ref("PP", "public"), "PP")}
    for name, (ref, rule) in specs.items():
        cfg = config(rule_of(rule))
        eps = {e: play_episode(cfg, d, ref.policy()) for e, d in enumerate(ds)}
        rt = round_table(eps, fb)
        rt["cell"] = name
        out.append(rt)
    return pd.concat(out, ignore_index=True)


# ----- individual-level models ------------------------------------------------------------


def add_lags(d: pd.DataFrame) -> pd.DataFrame:
    """Own previous decision and the streak of own C votes that produced no meeting."""
    d = d.sort_values(["cell", "episode", "member", "period"]).copy()
    episodes, _ = __import__("common").load_batch()
    meet = {}
    for (cell, ep), recs in episodes.items():
        for r in recs:
            meet[(cell, ep, r.period)] = bool(r.outcome)
    d["meeting_now"] = [meet[(c, e, p)] for c, e, p in zip(d.cell, d.episode, d.period)]
    prev_vote, streak = [], []
    for _, g in d.groupby(["cell", "episode", "member"], sort=False):
        pv, s, last_p = np.nan, 0, None
        for p, v, mt in zip(g.period, g.vote_c, g.meeting_now):
            # a gap in asked periods means a tau=0 round (after a meeting): reset
            if last_p is not None and p != last_p + 1:
                pv, s = np.nan, 0
            prev_vote.append(pv)
            streak.append(s)
            pv = v
            s = s + 1 if (v == 1 and not mt) else 0
            last_p = p
    d["prev_vote_c"] = prev_vote
    d["failed_streak"] = streak
    return d.sort_index()


def cell_logits(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cell, g in d.groupby("cell"):
        g = g.copy()
        g["own_any"] = (g.own > 0).astype(int)
        g["own_extra"] = np.maximum(g.own - 1, 0)
        g["tau1"] = (g.tau == 1).astype(int)
        g["tau_c"] = np.minimum(g.tau, 20) / 10
        g["period_c"] = np.minimum(g.period, 100) / 50
        f = "vote_c ~ own_any + own_extra + tau1 + tau_c + period_c"
        if cell.endswith("public"):
            f += " + others_with_issue"
        mod = smf.glm(f, g, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": g.episode})
        me = mod.get_margeff(at="overall")
        for name, coef, se, ame, ame_se in zip(mod.params.index, mod.params, mod.bse,
                                               ["(int)"] + list(me.margeff), ["(int)"] + list(me.margeff_se)):
            rows.append({"cell": cell, "term": name, "coef": coef, "se_cluster": se,
                         "ame": ame if name != "Intercept" else np.nan,
                         "ame_se": ame_se if name != "Intercept" else np.nan, "n": int(mod.nobs)})
    return pd.DataFrame(rows)


def strategy_profiles(d: pd.DataFrame) -> pd.DataFrame:
    """One row per member-episode: state-contingent C rates and a type label."""
    rows = []
    for (cell, ep, m), g in d.groupby(["cell", "episode", "member"]):
        r0 = g.loc[g.own == 0, "vote_c"]
        r1 = g.loc[g.own == 1, "vote_c"]
        r2 = g.loc[g.own >= 2, "vote_c"]
        rpos = g.loc[g.own >= 1, "vote_c"]
        c0 = r0.mean() if len(r0) else np.nan
        cpos = rpos.mean() if len(rpos) else np.nan
        c2 = r2.mean() if len(r2) else np.nan
        if len(rpos) == 0:
            t = "no_own_issue_observed"
        elif c0 >= 0.2:
            t = "collective_or_costless"  # coordinates often even with no own issue
        elif cpos >= 0.5:
            t = "own_issue_repair"
        elif len(r2) and c2 >= 0.5:
            t = "issue_tolerant_threshold2"
        else:
            t = "production_first"
        rows.append({"cell": cell, "episode": ep, "member": m, "n": len(g), "n_own0": len(r0), "n_own1": len(r1),
                     "n_own2p": len(r2), "c_own0": c0, "c_own1": r1.mean() if len(r1) else np.nan,
                     "c_own2p": c2, "c_ownpos": cpos, "type": t})
    return pd.DataFrame(rows)


# ----- main --------------------------------------------------------------------------------


def main() -> None:
    d = decisions()
    rt = rounds_table()
    report: dict = {}

    # data quality
    q = d.groupby("cell").agg(decisions=("vote_c", "size"), valid=("action_valid", "mean"),
                              parse_ok=("parse_ok", "mean"), input_tokens=("input_tokens", "sum"),
                              output_tokens=("output_tokens", "sum"), reasoning_tokens=("reasoning_tokens", "sum"),
                              latency_p50=("latency_s", "median"))
    report["data_quality"] = q.reset_index().to_dict("records")
    report["models_returned"] = d.model.value_counts().to_dict()
    report["team_rounds"] = int(len(rt))
    report["rounds_per_cell"] = rt.groupby("cell").size().to_dict()
    cost = (d.input_tokens.sum() * 0.10 + d.output_tokens.sum() * 0.50) / 1e6
    report["cost_usd_at_list_price"] = cost

    # text coding (needed early for the misread flag)
    tc = code(d.rationale)
    d = pd.concat([d, tc], axis=1)

    # outcome metrics: observed and benchmarks on the same shocks
    counts = seed_counts(rt)
    br = benchmark_rounds()
    bcounts = seed_counts(br.assign(info="", rule=""))
    fbw = bcounts.loc["FB", "welfare"]
    counts["fb_welfare"] = [fbw.loc[e] for e in counts.index.get_level_values("episode")]
    bcounts["fb_welfare"] = [fbw.loc[e] for e in bcounts.index.get_level_values("episode")]
    obs_tab = ratio_table(counts)
    bench_tab = ratio_table(bcounts)
    metrics_tab = pd.concat([obs_tab, bench_tab])
    metrics_tab.to_csv(OUT / "metrics_by_condition.csv")
    report["metrics_by_condition"] = metrics_tab.round(4).to_dict("index")

    # paired 2x2 contrasts with seed-cluster bootstrap
    bc = bootstrap_contrasts(counts)
    bc.to_csv(OUT / "contrasts_2x2_bootstrap.csv", index=False)

    # deviation from each cell's rational equilibrium (paired on seeds)
    dev = []
    for cell in CELLS:
        eq = "EQ-PC" if cell.startswith("PC") else "EQ-PP"
        a = counts.loc[cell, "welfare"]
        b = bcounts.loc[eq, "welfare"]
        r = counts.loc[cell, "rounds"]
        diff = (a - b) / r.sum()
        boots = []
        seeds = a.index.to_numpy()
        for _ in range(B):
            i = RNG.choice(seeds, len(seeds))
            boots.append((a.loc[i].sum() - b.loc[i].sum()) / r.loc[i].sum())
        dev.append({"cell": cell, "benchmark": eq, "welfare_gain_per_round": diff.sum(),
                    "ci_low": np.percentile(boots, 2.5), "ci_high": np.percentile(boots, 97.5)})
    pd.DataFrame(dev).to_csv(OUT / "welfare_vs_rational_equilibrium.csv", index=False)
    report["welfare_vs_rational_equilibrium"] = dev

    # vote rates by state
    d["own_bin"] = np.minimum(d.own, 3).map({0: "0", 1: "1", 2: "2", 3: "3+"})
    by_own = d.groupby(["cell", "own_bin"]).vote_c.agg(["mean", "size"]).reset_index()
    by_own.to_csv(OUT / "vote_rate_by_own_issues.csv", index=False)
    d["others_bin"] = np.minimum(d.others_with_issue, 2).map({0: "0", 1: "1", 2: "2+"})
    by_state = d.groupby(["cell", "own_bin", "others_bin"]).vote_c.agg(["mean", "size"]).reset_index()
    by_state.to_csv(OUT / "vote_rate_by_own_and_others.csv", index=False)
    d["tau_bin"] = pd.cut(d.tau, [0, 1, 2, 4, 7, 12, 1000], labels=["1", "2", "3-4", "5-7", "8-12", "13+"])
    by_tau = d.groupby(["cell", "tau_bin"], observed=True).agg(vote=("vote_c", "mean"),
                                                                misread=("misread_unavailable", "mean"),
                                                                n=("vote_c", "size")).reset_index()
    by_tau.to_csv(OUT / "vote_and_misread_by_tau.csv", index=False)
    d["period_bin"] = pd.cut(d.period, [0, 10, 25, 50, 100, 10000], labels=["2-10", "11-25", "26-50", "51-100", "101+"])
    by_period = d.groupby(["cell", "period_bin"], observed=True).vote_c.agg(["mean", "size"]).reset_index()
    by_period.to_csv(OUT / "vote_rate_by_period.csv", index=False)

    # alignment with the two benchmarks' prescriptions
    d["eq_vote"] = (d.own > 0).astype(int)  # rational equilibrium: C iff own issue (benchmarks.md §3.1)
    d["fb_vote"] = d.need.astype(int)
    align = d.groupby("cell").apply(lambda g: pd.Series({
        "match_EQ": (g.vote_c == g.eq_vote).mean(),
        "match_FB": (g.vote_c == g.fb_vote).mean(),
        "vote_C_when_FB_need": g.loc[g.need, "vote_c"].mean(),
        "vote_C_when_not_need": g.loc[~g.need, "vote_c"].mean(),
        "vote_C_own_issue_not_need": g.loc[(g.own > 0) & ~g.need, "vote_c"].mean(),
        "vote_C_no_own_issue_need": g.loc[(g.own == 0) & g.need, "vote_c"].mean(),
    }), include_groups=False)
    align.to_csv(OUT / "benchmark_alignment.csv")
    report["benchmark_alignment"] = align.round(4).to_dict("index")
    d["dW_bin"] = pd.cut(d.dW_FB, [-10, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 10])
    by_dw = d.groupby(["cell", "dW_bin"], observed=True).vote_c.agg(["mean", "size"]).reset_index()
    by_dw["dW_bin"] = by_dw.dW_bin.astype(str)
    by_dw.to_csv(OUT / "vote_rate_by_team_gain_FB.csv", index=False)

    # individual logits
    d = add_lags(d)
    lg = cell_logits(d)
    lg.to_csv(OUT / "logit_by_cell_clustered.csv", index=False)

    # learning from failed calls (PP mainly): C rate by own failed-C streak
    d["streak_bin"] = np.minimum(d.failed_streak, 4)
    streak = d[d.own > 0].groupby(["cell", "streak_bin"]).vote_c.agg(["mean", "size"]).reset_index()
    streak.to_csv(OUT / "vote_rate_by_failed_streak_own_issue.csv", index=False)
    pp = d[d.rule == "PP"].copy()
    pp["own_any"] = (pp.own > 0).astype(int)
    pp["streak_c"] = np.minimum(pp.failed_streak, 10)
    pp["tau_c"] = np.minimum(pp.tau, 20) / 10
    m_st = smf.glm("vote_c ~ own_any + np.minimum(own,4) + streak_c + tau_c + public", pp,
                   family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": pp.episode})
    report["pp_failed_streak_logit"] = {k: {"coef": m_st.params[k], "se": m_st.bse[k]} for k in m_st.params.index}

    # strategy profiles
    sp_ = strategy_profiles(d)
    sp_.to_csv(OUT / "strategy_profiles_member_episode.csv", index=False)
    types = sp_.groupby("cell").type.value_counts(normalize=True).unstack(fill_value=0)
    types.to_csv(OUT / "strategy_type_shares.csv")
    report["strategy_type_shares"] = types.round(4).to_dict("index")

    # text channel
    theme_cols = list(THEMES) + ["misread_unavailable"]
    prev = d.groupby(["cell", "action"])[theme_cols].mean()
    prev.to_csv(OUT / "text_theme_prevalence.csv")
    report["text_theme_prevalence"] = prev.round(4).reset_index().to_dict("records")
    sd = d.groupby("cell").apply(lambda g: pd.Series({
        "implied_determined_share": (g.implied != "unclear").mean(),
        "say_do_agreement_when_determined": (g.loc[g.implied != "unclear", "implied"] == g.loc[g.implied != "unclear", "action"]).mean(),
        "misread_share": g.misread_unavailable.mean(),
        "misread_share_tau1": g.loc[g.tau == 1, "misread_unavailable"].mean(),
        "misread_share_tau2plus": g.loc[g.tau >= 2, "misread_unavailable"].mean(),
        "C_rate_when_misread": g.loc[g.misread_unavailable, "vote_c"].mean(),
    }), include_groups=False)
    sd.to_csv(OUT / "say_do_and_misread.csv")
    report["say_do_and_misread"] = sd.round(4).to_dict("index")
    # theme -> action association (pooled), and text-only predictive power
    from sklearn_free import auc  # local tiny helper
    Xs = d[list(THEMES)].astype(int)
    text_model = sm.Logit(d.vote_c, sm.add_constant(Xs)).fit(disp=0)
    state_X = pd.DataFrame({"own_any": (d.own > 0).astype(int), "own": np.minimum(d.own, 4),
                            "oth": d.others_with_issue * d.public, "tau": np.minimum(d.tau, 20),
                            "pc": d.pc, "pub": d.public})
    state_model = sm.Logit(d.vote_c, sm.add_constant(state_X)).fit(disp=0)
    report["predict_action"] = {"auc_text_only": auc(d.vote_c, text_model.predict()),
                                "auc_state_only": auc(d.vote_c, state_model.predict()),
                                "text_coef": text_model.params.round(3).to_dict()}
    # samples for the manual precision check of the misread flag
    d.loc[d.misread_unavailable, ["cell", "tau", "action", "rationale"]].sample(60, random_state=7).to_csv(
        OUT / "misread_flag_sample_for_manual_check.csv", index=False)
    d[["call_id", "cell", "episode", "period", "member", "tau", "own", "others_total", "vote_c"] + theme_cols + ["implied"]].to_csv(
        OUT / "text_codes_per_decision.csv.gz", index=False, compression="gzip")

    save_json(report, OUT / "task1_summary.json")
    make_figures(metrics_tab, by_own, by_dw, by_tau, by_period, streak)
    print("task1 done")


def make_figures(metrics_tab, by_own, by_dw, by_tau, by_period, streak) -> None:
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.2))
    for cell in CELLS:
        g = by_own[by_own.cell == cell]
        ax[0].plot(g.own_bin, g["mean"], "o-", color=COLORS[cell], label=cell)
    ax[0].set(xlabel="own unresolved issues", ylabel="P(COORDINATE)", title="Vote rate by own issues")
    ax[0].legend(frameon=False)
    for cell in CELLS:
        g = by_dw[(by_dw.cell == cell) & (by_dw["size"] >= 30)]
        mids = [pd.Interval(float(s.split(",")[0][1:]), float(s.split(",")[1][:-1])).mid for s in g.dW_bin]
        mids = np.clip(mids, -2.5, 2)
        ax[1].plot(mids, g["mean"], "o-", color=COLORS[cell])
    ax[1].axvline(0, color="grey", lw=0.8, ls="--")
    ax[1].set(xlabel="team gain from meeting now, dW (FB continuation)", ylabel="P(COORDINATE)", title="Vote rate vs team need")
    cells = CELLS + ["FB", "EQ-PC", "EQ-PP"]
    t = metrics_tab.loc[cells]
    x = np.arange(len(cells))
    ax[2].bar(x - 0.2, t.team_coord_rate, 0.4, label="team coordination rate", color="#555")
    ax[2].bar(x + 0.2, t.individual_coord_rate, 0.4, label="individual coordination rate", color="#bbb")
    ax[2].set_xticks(x, cells, rotation=45, ha="right")
    ax[2].legend(frameon=False)
    ax[2].set_title("Individual vs team coordination")
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig1_votes_and_coordination.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(11, 3.2))
    for cell in CELLS:
        g = by_tau[by_tau.cell == cell]
        ax[0].plot(g.tau_bin.astype(str), g.vote, "o-", color=COLORS[cell], label=cell)
        ax[1].plot(g.tau_bin.astype(str), g.misread, "o-", color=COLORS[cell])
        g2 = by_period[by_period.cell == cell]
        ax[2].plot(g2.period_bin.astype(str), g2["mean"], "o-", color=COLORS[cell])
    ax[0].set(xlabel="rounds worked since last meeting (tau)", ylabel="P(COORDINATE)", title="Vote rate by tau")
    ax[0].legend(frameon=False)
    ax[1].set(xlabel="tau", ylabel="share of rationales", title="Says a meeting is impossible now")
    ax[2].set(xlabel="period", ylabel="P(COORDINATE)", title="Vote rate over the episode")
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig2_tau_misread_period.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(4.2, 3.2))
    t = metrics_tab.loc[CELLS + ["FB", "EQ-PC", "EQ-PP"]]
    ax.bar(range(len(t)), t.efficiency_vs_FB, color=[COLORS.get(c, "#888") for c in t.index])
    ax.set_xticks(range(len(t)), t.index, rotation=45, ha="right")
    ax.set_ylim(0.75, 1.01)
    ax.set_ylabel("welfare / FB welfare (same shocks)")
    ax.set_title("Paired efficiency")
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig3_efficiency.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
