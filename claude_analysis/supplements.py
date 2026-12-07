"""Supplementary analyses (added after the main Task 1-3 runs).

S1 (Task 1) Fixed-vote recount: keep every logged vote, history and state, and
   only change the counting threshold of that round (K=1 vs K=4). Splits the
   PC-PP gap in meeting rates into a "counting rule" part and a "how members
   vote" part. Instantaneous only: later states would differ under the other rule.
S2 (Task 2) Within-round vote correlation: with probability w the four votes
   share one uniform draw (comonotone), otherwise they are independent; the
   marginal vote probabilities are the first-stage CCPs. w is fitted per cell by
   maximum likelihood on the number of C votes per round, then the stationary
   team outcomes are recomputed by exact DP.
S3 (Task 3) The same correlation applied to the simulator: static base rules
   and the issue-aware adaptive orchestrator, re-solved with correlated votes.

Run from the repo root after task1-3:  uv run python claude_analysis/supplements.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import behavior_dp as B  # noqa: E402
import common  # noqa: E402
import task2_structural as T2  # noqa: E402
import task3_scheduling as T3  # noqa: E402

RNG = np.random.default_rng(31)


# ----- S1 ----------------------------------------------------------------------------------


def fixed_vote_recount() -> tuple[pd.DataFrame, pd.DataFrame]:
    rt = common.rounds_table()
    el = rt[rt.eligible].copy()
    el["meet_K1"] = el.n_votes_c >= 1
    el["meet_K4"] = el.n_votes_c >= 4
    rows = []
    for cell, g in el.groupby("cell"):
        rows.append({"cell": cell, "eligible_rounds": len(g), "actual_meeting_rate": g.outcome_c.mean(),
                     "recount_K1": g.meet_K1.mean(), "recount_K4": g.meet_K4.mean(),
                     "need_rate": g.need.mean(),
                     "missed_if_K1": 1 - g.loc[g.need, "meet_K1"].mean(), "missed_if_K4": 1 - g.loc[g.need, "meet_K4"].mean(),
                     "false_if_K1": (~g.loc[g.meet_K1, "need"]).mean() if g.meet_K1.any() else np.nan,
                     "false_if_K4": (~g.loc[g.meet_K4, "need"]).mean() if g.meet_K4.any() else np.nan})
    tab = pd.DataFrame(rows)

    def decompose(sub_el):
        out = {}
        for info in ("private", "public"):
            pc = sub_el[sub_el.cell == f"PC-{info}"]
            pp = sub_el[sub_el.cell == f"PP-{info}"]
            total = pc.meet_K1.mean() - pp.meet_K4.mean()
            # counting effect on each vote history, averaged
            count = ((pc.meet_K1.mean() - pc.meet_K4.mean()) + (pp.meet_K1.mean() - pp.meet_K4.mean())) / 2
            out[info] = (total, count, total - count)
        return out

    point = decompose(el)
    seeds = np.arange(30)
    boots = {i: [] for i in ("private", "public")}
    by_seed = {s: el[el.episode == s] for s in seeds}
    for _ in range(4000):
        pick = RNG.choice(seeds, 30)
        sub = pd.concat([by_seed[s] for s in pick])
        for info, v in decompose(sub).items():
            boots[info].append(v)
    dec = []
    for info, (t, c, b) in point.items():
        arr = np.array(boots[info])
        lo, hi = np.percentile(arr, [2.5, 97.5], axis=0)
        dec.append({"info": info, "PC_minus_PP_meeting_rate": t, "ci_total": [lo[0], hi[0]],
                    "counting_rule_part": c, "ci_counting": [lo[1], hi[1]],
                    "vote_behaviour_part": b, "ci_behaviour": [lo[2], hi[2]]})
    return tab, pd.DataFrame(dec)


# ----- S2 ----------------------------------------------------------------------------------


def comonotone_dist(p: np.ndarray) -> np.ndarray:
    """P(#C = k) when all votes use one uniform: vote_i = u < p_i."""
    s = np.sort(p, axis=-1)[..., ::-1]
    n = s.shape[-1]
    padded = np.concatenate([np.ones(s.shape[:-1] + (1,)), s, np.zeros(s.shape[:-1] + (1,))], axis=-1)
    return padded[..., :n + 1] - padded[..., 1:n + 2]


def indep_dist(p: np.ndarray) -> np.ndarray:
    n = p.shape[-1]
    dist = np.zeros(p.shape[:-1] + (n + 1,))
    dist[..., 0] = 1
    for i in range(n):
        new = dist * (1 - p[..., i:i + 1])
        new[..., 1:] += dist[..., :-1] * p[..., i:i + 1]
        dist = new
    return dist


def fit_correlation(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    grid = np.linspace(0, 0.99, 100)
    for cell, g in d.groupby("cell"):
        w4 = g.sort_values("member").groupby(["episode", "period"])
        P = np.stack(w4.ccp.apply(np.array).to_numpy())  # (rounds, 4)
        k = w4.vote_c.sum().to_numpy()
        di, dc = indep_dist(P), comonotone_dist(P)
        li, lc = di[np.arange(len(k)), k], dc[np.arange(len(k)), k]
        ll = [np.log((1 - w) * li + w * lc + 1e-300).sum() for w in grid]
        w = float(grid[int(np.argmax(ll))])
        K = 1 if cell.startswith("PC") else 4
        pred_meet_ind = di[:, K:].sum(1).mean()
        pred_meet_cor = ((1 - w) * di[:, K:].sum(1) + w * dc[:, K:].sum(1)).mean()
        obs = np.bincount(k, minlength=5)
        pred_ind = di.sum(0)
        pred_cor = ((1 - w) * di + w * dc).sum(0)
        rows.append({"cell": cell, "w_common_shock": w, "loglik_independent": ll[0], "loglik_correlated": max(ll),
                     "obs_meeting_rate_eligible": (k >= K).mean(), "pred_meeting_independent": pred_meet_ind,
                     "pred_meeting_correlated": pred_meet_cor,
                     **{f"obs_{j}C": int(obs[j]) for j in range(5)},
                     **{f"indep_{j}C": float(pred_ind[j]) for j in range(5)},
                     **{f"corr_{j}C": float(pred_cor[j]) for j in range(5)}})
    return pd.DataFrame(rows)


def corr_q(pr: B.Prepared, p: np.ndarray, mech: B.Mech, w: float) -> np.ndarray:
    """Team meeting probability with a common-shock weight w on the votes."""
    q_ind = B.team_meet_prob(pr, p, mech)
    if w == 0:
        return q_ind
    s = np.sort(p, axis=0)[::-1]  # (n, S) descending
    q_vote_c = s[mech.K - 1] if mech.K <= p.shape[0] else np.zeros(p.shape[1])
    q_c = np.where(pr.tau >= mech.m, q_vote_c, 0.0)
    if mech.M is not None:
        q_c = np.where(pr.tau >= mech.M, 1.0, q_c)
    q_c = np.where(pr.tau >= 1, q_c, 0.0)
    return (1 - w) * q_ind + w * q_c


def stationary(pr, q, p, mech):
    m = B.summarize_policy(pr, q, p, mech, B.fb_need(pr))
    return {k: m[k] for k in ("welfare_per_round", "team_coord_rate", "missed_coord_rate", "false_coord_rate", "mean_backlog")}


def main() -> None:
    out1, out2, out3 = common.out_dir("task1"), common.out_dir("task2"), common.out_dir("task3")
    report = {}

    tab, dec = fixed_vote_recount()
    tab.to_csv(out1 / "fixed_vote_recount.csv", index=False)
    dec.to_csv(out1 / "fixed_vote_decomposition.csv", index=False)
    report["S1_fixed_vote_recount"] = tab.round(4).to_dict("records")
    report["S1_decomposition"] = dec.to_dict("records")

    d = pd.read_pickle(out2 / "decisions_with_gains.pkl")
    corr = fit_correlation(d)
    corr.to_csv(out2 / "within_round_correlation.csv", index=False)
    report["S2_within_round_correlation"] = corr.round(4).to_dict("records")

    # S2b: stationary replay with correlated votes (first-stage CCP as members)
    pr = B.prepare(B.space(T2.TAU_CAP))
    rows = []
    for cell in common.CELLS:
        mod = T2.fit_ccp(d, cell)
        p = T2.ccp_on_space(mod, pr)
        mech = B.Mech(K=1 if cell.startswith("PC") else 4, info=cell.split("-")[1])
        w = float(corr.set_index("cell").loc[cell, "w_common_shock"])
        for label, ww in (("independent", 0.0), ("correlated", w)):
            q = corr_q(pr, p, mech, ww)
            rows.append({"cell": cell, "votes": label, "w": ww, **stationary(pr, q, p, mech)})
    rep = pd.DataFrame(rows)
    rep.to_csv(out2 / "replay_correlated_votes.csv", index=False)
    report["S2_replay"] = rep.round(4).to_dict("records")

    # S3: simulator with correlated votes (pooled w), static base rules + adaptive
    w_bar = float(corr.w_common_shock.mean())
    par = T3.load_params()
    menu = T3.action_menu(par)
    zero = {"c_C": 0.0, "c_I": 0.0, "c_K": 0.0}
    rows = []
    for ww, label in ((0.0, "independent"), (w_bar, f"correlated (w={w_bar:.2f})")):
        menu_w = []
        for mech, p, q, ev in menu:
            qw = corr_q(pr, p, mech, ww)
            menu_w.append((mech, p, qw, ev))
            if mech.K in (1, 2, 4):
                rows.append({"votes": label, "policy": f"static {mech.label}", **stationary(pr, qw, p, mech)})
        pol, _, _ = T3.policy_iteration(menu_w, zero)
        m, _, _ = T3.mixed_summary(menu_w, pol)
        rows.append({"votes": label, "policy": "adaptive (exact DP)", **{k: m[k] for k in
                     ("welfare_per_round", "team_coord_rate", "missed_coord_rate", "false_coord_rate", "mean_backlog")}})
    sim = pd.DataFrame(rows)
    sim.to_csv(out3 / "simulator_correlated_votes.csv", index=False)
    report["S3_simulator_correlated_votes"] = sim.round(4).to_dict("records")
    report["S3_note"] = ("Votes are re-aggregated with the common shock but members' vote probabilities are "
                         "kept at the independent-vote fixed point (not re-solved).")
    common.save_json(report, common.OUT / "supplements_summary.json")
    print("supplements done")


if __name__ == "__main__":
    main()
