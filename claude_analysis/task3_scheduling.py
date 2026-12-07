"""Task 3 (independent re-analysis): behavioural-agent simulator and scheduling.

Lower level: members vote by the structural logit estimated in Task 2, solved
as a quantal-response fixed point under each mechanism (qre.py). Upper level:
an orchestrator picks the mechanism u = (K, m, M, I, theta); it never votes for
the members.

Parts
  A  static mechanisms (R&C families + K-out-of-S + time rules + information), exact DP
  B  adaptive orchestrator that sees the issue state: exact policy iteration,
     tabular Q-learning and linear ADP (mentor's spec) on the same model
  C  issue-blind orchestrator: time-dependent switching rules, exact search
  D  test-set simulation (1,000 new episodes, common random numbers): six metrics
  E  robustness: alpha/lambda bounds, intercept scenarios, tau=1 artefact,
     heterogeneous teams (latent classes), operating costs, reward shaping

Run from the repo root:  uv run python claude_analysis/task3_scheduling.py
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import behavior_dp as B  # noqa: E402
import common  # noqa: E402
import qre  # noqa: E402

OUT = common.out_dir("task3")
T2 = common.OUT / "task2" / "task2_summary.json"
TAU_CAP = 15
INFOS = ("private", "public")
import os
SMOKE = os.environ.get("SMOKE") == "1"  # tiny run to test the pipeline

_PR = None


def PR() -> B.Prepared:
    global _PR
    if _PR is None:
        _PR = B.prepare(B.space(TAU_CAP))
    return _PR


# ----- parameters from Task 2 -------------------------------------------------------------


def load_params(path: Path = T2) -> dict:
    s = json.loads(path.read_text(encoding="utf-8"))
    m = s["main_spec"]
    pr_ = m["params"]
    b0 = {c: pr_["const"] + pr_.get(c, 0.0) for c in common.CELLS}
    return {"alpha": m["alpha"], "lambda": m["lambda"], "b_tau1": pr_["tau1"], "b0_cell": b0,
            "alpha_ci": m["bootstrap"]["alpha_ci"], "lambda_ci": m["bootstrap"]["lambda_ci"],
            "mixture": s.get("mixture")}


def b0_for(par: dict, K: int, info: str, scenario: str = "interp", voters=None) -> float:
    pc, pp = par["b0_cell"][f"PC-{info}"], par["b0_cell"][f"PP-{info}"]
    if voters is not None or K == 1:
        return pc  # a single decider faces a PC-like situation
    if K >= 4:
        return pp
    if scenario == "PC-like":
        return pc
    if scenario == "PP-like":
        return pp
    w = (K - 1) / 3
    return (1 - w) * pc + w * pp


def params_for(par: dict, mech: B.Mech, scenario="interp", alpha=None, lam=None, b_tau1=None) -> qre.Params:
    return qre.Params(alpha=par["alpha"] if alpha is None else alpha,
                      lam=par["lambda"] if lam is None else lam,
                      b0=b0_for(par, mech.K, mech.info, scenario, mech.voters),
                      b_tau1=par["b_tau1"] if b_tau1 is None else b_tau1)


# ----- static evaluation ------------------------------------------------------------------


def fb_policy(pr: B.Prepared):
    need = B.fb_need(pr)
    return need.astype(float)


def solve_static(mech: B.Mech, qp: qre.Params, p0=None):
    pr = PR()
    if mech.K > pr.out.shape[0]:  # vote-free rule (FI): votes do not matter
        p = np.zeros_like(pr.out)
        q = B.team_meet_prob(pr, p, mech)
        return p, q, {"iterations": 0, "converged": True, "max_change": 0.0}
    p, q, _, info = qre.solve(pr, mech, qp, p0=p0)
    return p, q, info


def static_row(args):
    mech, qp, family = args
    pr = PR()
    t = time.time()
    p, q, info = solve_static(mech, qp)
    m = B.summarize_policy(pr, q, p, mech, B.fb_need(pr))
    return {"family": family, "label": mech.label, "K": mech.K, "m": mech.m, "M": mech.M, "info": mech.info,
            "theta": mech.theta, "HS": mech.voters is not None, **m, **info, "secs": time.time() - t}


def static_grid(par: dict) -> list:
    rows = []
    for info in INFOS:
        for K in (1, 2, 3, 4):
            for m in (1, 2, 3, 4, 5, 6):
                for M in (None, 4, 5, 6, 7, 8, 10, 12):
                    if M is not None and M <= m:
                        continue
                    mech = B.Mech(K=K, m=m, M=M, info=info)
                    fam = {1: "PC", 4: "PP"}.get(K, f"K{K}-of-4")
                    if m > 1 and M is None:
                        fam += "-Cmin"
                    elif M is not None and m == 1:
                        fam += "-Cmax"
                    elif M is not None:
                        fam += "-Cmin-Cmax"
                    rows.append((mech, params_for(par, mech), fam))
        rows.append((B.Mech(K=1, info=info, voters=(0,)), params_for(par, B.Mech(K=1, info=info, voters=(0,))), "HS"))
    for T1 in range(2, 15):  # FI(T): meet every T = T1 + 1 periods
        mech = B.Mech(K=5, M=T1, info="private")
        rows.append((mech, params_for(par, B.Mech(K=4, info="private")), "FI"))
    return rows


def run_parallel(rows, workers=12):
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(static_row, rows, chunksize=2))


# ----- adaptive orchestrator (sees the issue state) --------------------------------------


def action_menu(par: dict, scenario="interp", alpha=None, lam=None, b_tau1=None, team_params=None):
    """Regime-wise member responses: for each vote rule u = (K, I) the static
    quantal-response policy p_u(s). Returns list of (mech, p, q, ev)."""
    pr = PR()
    jobs = []
    for info in INFOS:
        for K in (1, 2, 3, 4):
            mech = B.Mech(K=K, info=info)
            qp = team_params(mech) if team_params else params_for(par, mech, scenario, alpha, lam, b_tau1)
            jobs.append((mech, qp))
    with ProcessPoolExecutor(max_workers=8) as ex:
        sols = list(ex.map(_solve_job, jobs))
    menu = []
    for (mech, _), (p, q) in zip(jobs, sols):
        _, ev = B.meet_and_votes(pr, p, mech)
        menu.append((mech, p, q, ev))
    return menu


def _solve_job(job):
    mech, qp = job
    p, q, _ = solve_static(mech, qp)
    return p, q


def costs_of(mech: B.Mech, c: dict) -> tuple[float, float]:
    """(per-round cost, per-meeting cost) of running mechanism u."""
    per_round = c.get("c_I", 0.0) * (mech.info == "public") + c.get("c_K", 0.0) * (mech.K not in (1, 4))
    return per_round, c.get("c_C", 0.0)


def policy_iteration(menu, c: dict, max_iter=50):
    """Exact optimal orchestrator policy over the menu (Bellman, policy iteration)."""
    pr = PR()
    delta = pr.sp.config.delta
    team_out = pr.out.sum(0)
    Qs = np.stack([u[2] for u in menu])  # (A, S) meeting probabilities
    rc = np.array([costs_of(u[0], c) for u in menu])  # (A, 2)
    R = (1 - Qs) * team_out[None, :] - rc[:, :1] - Qs * rc[:, 1:2]
    pol = np.zeros(Qs.shape[1], dtype=int)
    for it in range(max_iter):
        q = Qs[pol, np.arange(len(pol))]
        r = R[pol, np.arange(len(pol))]
        W = B.evaluate(pr, q, r[None, :], premultiplied=True)[0]
        cont = (1 - Qs) * (pr.p_prod @ W)[None, :] + Qs * W[0]
        Qval = R + delta * cont
        best = Qval.argmax(0)
        # keep the current action on ties (stability)
        keep = Qval[pol, np.arange(len(pol))] >= Qval[best, np.arange(len(pol))] - 1e-10
        new = np.where(keep, pol, best)
        if np.array_equal(new, pol):
            break
        pol = new
    return pol, W, Qval


def mixed_summary(menu, pol):
    pr = PR()
    idx = np.arange(len(pol))
    p = np.stack([u[1] for u in menu])[pol, :, idx].T  # (n, S)
    q = np.stack([u[2] for u in menu])[pol, idx]
    ev = np.stack([u[3] for u in menu])[pol, idx]
    m = B.summarize_policy(pr, q, p, menu[0][0], B.fb_need(pr), ev=ev)
    occ = B.occupancy(pr, q)
    infos = np.array([u[0].info == "public" for u in menu])[pol]
    Ks = np.array([u[0].K for u in menu])[pol]
    el = pr.tau >= 1
    m["public_share"] = float((occ * infos)[el].sum() / occ[el].sum())
    for K in (1, 2, 3, 4):
        m[f"share_K{K}"] = float((occ * (Ks == K))[el].sum() / occ[el].sum())
    return m, p, q


def net_value(m: dict, menu_or_mech, c: dict, pol=None) -> float:
    """Net objective per round = welfare - costs (stationary shares)."""
    w = m["welfare_per_round"] - c.get("c_C", 0.0) * m["team_coord_rate"]
    if pol is None:
        mech = menu_or_mech
        per_round, _ = costs_of(mech, c)
        return w - per_round
    w -= c.get("c_I", 0.0) * m.get("public_share", 0.0)
    w -= c.get("c_K", 0.0) * (m.get("share_K2", 0) + m.get("share_K3", 0))
    return w


def consistent_orchestrator(par, menu, pol0, c, scenario="interp", iters=30):
    """Robustness: members anticipate the orchestrator's policy. Their
    continuation values are computed under the orchestrator-induced team policy,
    and the orchestrator re-optimises against those responses."""
    pr = PR()
    delta = pr.sp.config.delta
    team_out = pr.out.sum(0)
    n, S = pr.out.shape
    idx = np.arange(S)
    pol = pol0.copy()
    p_cur = np.stack([u[1] for u in menu])[pol, :, idx].T
    hist = []
    for it in range(iters):
        q_cur = np.stack([u[2] for u in menu])[pol, idx] if it == 0 else q_cur
        V = B.evaluate(pr, q_cur)
        dpi, dw = B.gains(pr, V)
        occ = B.occupancy(pr, q_cur)
        g = (1 - par["alpha"]) * dpi + par["alpha"] * dw[None, :]
        g_priv = B.private_average(pr, g, occ)
        Qs, Ps, EVs = [], [], []
        for mech, *_ in menu:
            base = b0_for(par, mech.K, mech.info, scenario) + par["b_tau1"] * (pr.tau == 1)
            gg = g_priv if mech.info == "private" else g
            p_u = qre.sigmoid(base[None, :] + par["lambda"] * gg)
            q_u, ev_u = B.meet_and_votes(pr, p_u, mech)
            Qs.append(q_u)
            Ps.append(p_u)
            EVs.append(ev_u)
        Qs = np.stack(Qs)
        rc = np.array([costs_of(u[0], c) for u in menu])
        R = (1 - Qs) * team_out[None, :] - rc[:, :1] - Qs * rc[:, 1:2]
        q_pol = Qs[pol, idx]
        W = B.evaluate(pr, q_pol, R[pol, idx][None, :], premultiplied=True)[0]
        Qval = R + delta * ((1 - Qs) * (pr.p_prod @ W)[None, :] + Qs * W[0])
        best = Qval.argmax(0)
        keep = Qval[pol, idx] >= Qval[best, idx] - 1e-10
        new = np.where(keep, pol, best)
        q_new = Qs[new, idx]
        change = float(np.abs(q_new - q_cur).max())
        hist.append({"iter": it, "policy_changes": int((new != pol).sum()), "max_q_change": change})
        pol, q_cur = new, 0.5 * q_cur + 0.5 * q_new
        if hist[-1]["policy_changes"] == 0 and change < 1e-6:
            break
    menu_c = [(u[0], Ps[k], Qs[k], EVs[k]) for k, u in enumerate(menu)]
    m, _, _ = mixed_summary(menu_c, pol)
    return pol, m, hist


# ----- tabular Q-learning on the simulator ------------------------------------------------


def features_phi(pr: B.Prepared):
    """Compressed orchestrator state (team issues, members with issues, tau)."""
    tot = np.minimum(pr.own.sum(0), 6)
    k = (pr.own > 0).sum(0)
    t = np.minimum(pr.tau, 8)
    return (tot * 5 + k) * 9 + t, 7 * 5 * 9


def q_learning(menu, c, rounds=3_000_000, batch=2000, eps0=0.3, seed=11, checkpoints=12):
    pr = PR()
    rng = np.random.default_rng(seed)
    phi, n_phi = features_phi(pr)
    A = len(menu)
    Qs = np.stack([u[2] for u in menu])
    rc = np.array([costs_of(u[0], c) for u in menu])
    team_out = pr.out.sum(0)
    delta = pr.sp.config.delta
    Qtab = np.full((n_phi, A), team_out.max() / (1 - delta) * 0.95)  # optimistic start
    visits = np.zeros((n_phi, A))
    s = np.zeros(batch, dtype=int)  # flat state index, start at (0, 0)
    steps = rounds // batch
    curve = []
    cps = set(np.unique(np.geomspace(5, steps, checkpoints).astype(int)))
    succ = pr.p_prod  # sample next production state from its row
    indptr, indices, data = succ.indptr, succ.indices, succ.data
    for step in range(1, steps + 1):
        f = phi[s]
        eps = max(0.02, eps0 * (1 - step / steps))
        greedy = Qtab[f].argmax(1)
        a = np.where(rng.random(batch) < eps, rng.integers(0, A, batch), greedy)
        qm = Qs[a, s]
        meet = rng.random(batch) < qm
        r = np.where(meet, -rc[a, 1], team_out[s]) - rc[a, 0]
        # next state
        nxt = np.zeros(batch, dtype=int)
        prod = ~meet
        u = rng.random(batch)
        for j in np.flatnonzero(prod):
            lo, hi = indptr[s[j]], indptr[s[j] + 1]
            cum = np.cumsum(data[lo:hi])
            nxt[j] = indices[lo + min(np.searchsorted(cum, u[j]), hi - lo - 1)]
        # random termination: restart episode with prob 1 - delta (target uses delta as discount)
        target = r + delta * Qtab[phi[nxt]].max(1)
        visits[f, a] += 1
        lr = 1.0 / visits[f, a] ** 0.6
        np.add.at(Qtab, (f, a), 0)  # no-op to keep shapes explicit
        Qtab[f, a] += lr * (target - Qtab[f, a])
        end = rng.random(batch) > delta
        s = np.where(end, 0, nxt)
        if step in cps:
            pol = Qtab[phi].argmax(1)
            m, _, _ = mixed_summary(menu, pol)
            curve.append({"simulated_rounds": step * batch, "welfare_per_round": m["welfare_per_round"],
                          "net": net_value(m, menu, c, pol)})
    pol = Qtab[phi].argmax(1)
    return pol, curve


def linear_adp(menu, c, iters=60):
    """Mentor's ADP: V(S) ~ w0 + w1 xbar + w2 xmax + w3 #{x>0} + w4 tau (+ tau^2, xbar*tau),
    fitted value iteration with occupancy-weighted least squares; greedy policy."""
    pr = PR()
    delta = pr.sp.config.delta
    team_out = pr.out.sum(0)
    xbar = pr.own.mean(0)
    xmax = pr.own.max(0)
    k = (pr.own > 0).sum(0)
    t = np.minimum(pr.tau, 15)
    Phi = np.column_stack([np.ones_like(xbar), xbar, xmax, k, t, t**2 / 15, xbar * t])
    Qs = np.stack([u[2] for u in menu])
    rc = np.array([costs_of(u[0], c) for u in menu])
    R = (1 - Qs) * team_out[None, :] - rc[:, :1] - Qs * rc[:, 1:2]
    w = np.zeros(Phi.shape[1])
    pol = np.zeros(Qs.shape[1], dtype=int)
    weights = None
    for it in range(iters):
        W = Phi @ w
        Qval = R + delta * ((1 - Qs) * (pr.p_prod @ W)[None, :] + Qs * W[0])
        target = Qval.max(0)
        pol = Qval.argmax(0)
        q = Qs[pol, np.arange(len(pol))]
        weights = B.occupancy(pr, q) + 1e-6
        sw = np.sqrt(weights)
        w_new = np.linalg.lstsq(Phi * sw[:, None], target * sw, rcond=None)[0]
        if np.abs(w_new - w).max() < 1e-6:
            w = w_new
            break
        w = w_new
    return pol, dict(zip(["const", "xbar", "xmax", "n_with_issue", "tau", "tau2", "xbar_tau"], w.round(4)))


# ----- issue-blind orchestrator: time-dependent switching --------------------------------


def time_switch_search(menu, c):
    pr = PR()
    res = []
    by = {(u[0].K, u[0].info): k for k, u in enumerate(menu)}
    for info in INFOS:
        for K1 in (1, 2, 3, 4):
            for K2 in (1, 2, 3, 4):
                if K1 == K2:
                    continue
                for T in range(2, 13):
                    pol = np.where(pr.tau < T, by[(K1, info)], by[(K2, info)])
                    m, _, _ = mixed_summary(menu, pol)
                    res.append({"info": info, "K_before": K1, "K_after": K2, "switch_tau": T,
                                **m, "net": net_value(m, menu, c, pol)})
    return pd.DataFrame(res)


# ----- test-set simulation -----------------------------------------------------------------


def simulate(policy_p, policy_mech, n_ep=None, base_seed=77777):
    """Simulate episodes with stochastic votes. policy_p: (n, S) vote probabilities
    per state; policy_mech: callable state-index array -> (K array, m, M) via a
    per-state rule table (K_of_state (S,), forced (S,) bool)."""
    pr = PR()
    n_ep = n_ep or (40 if SMOKE else 1000)
    K_of, forced, allowed = policy_mech
    draws = [__import__("meeting_game.episode", fromlist=["draw_episode"]).draw_episode(base_seed, e, 4, common.DELTA)
             for e in range(n_ep)]
    fb_need = B.fb_need(pr)
    rows = []
    rng = np.random.default_rng(base_seed + 1)
    for e, d in enumerate(draws):
        x = np.zeros(4, dtype=int)
        tau = 0
        tot = dict(rounds=0, meetings=0, welfare=0.0, votes=0, el_members=0, conv=0, need=0, missed=0, false=0,
                   repair=0, cleared=0, arrivals=0, backlog=0)
        for t in range(d.length):
            s = B.state_index(pr, x[None, :], np.array([tau]))[0]
            tot["rounds"] += 1
            tot["backlog"] += x.sum()
            if tau >= 1:
                votes = rng.random(4) < policy_p[:, s]
                k = votes.sum()
                meet = bool(forced[s]) or (allowed[s] and k >= K_of[s])
                tot["votes"] += k
                tot["el_members"] += 4
                tot["need"] += fb_need[s]
                if meet:
                    tot["conv"] += k
            else:
                meet = False
            if meet:
                tot["meetings"] += 1
                tot["false"] += not fb_need[s]
                tot["repair"] += x.sum() > 0
                tot["cleared"] += x.sum()
                x[:] = 0
                tau = 0
            else:
                if tau >= 1 and fb_need[s]:
                    tot["missed"] += 1
                tot["welfare"] += float((common.V * common.DECAY ** x).sum())
                arr = (d.uniforms[t, :4] < common.P).astype(int)
                tot["arrivals"] += arr.sum()
                x = x + arr
                tau += 1
        rows.append(tot)
    return pd.DataFrame(rows)


def sim_metrics(df: pd.DataFrame, rng=np.random.default_rng(5), B_=2000) -> dict:
    def ratios(g):
        s = g.sum()
        return {"welfare_per_round": s.welfare / s.rounds, "team_coord_rate": s.meetings / s.rounds,
                "individual_coord_rate": s.votes / max(s.el_members, 1), "false_coord_rate": s["false"] / max(s.meetings, 1),
                "missed_coord_rate": s.missed / max(s.need, 1), "repair_precision": s.repair / max(s.meetings, 1),
                "repair_coverage": s.cleared / max(s.arrivals, 1), "mean_backlog": s.backlog / s.rounds,
                "vote_conversion": s.conv / max(s.votes, 1)}
    point = ratios(df)
    boots = [ratios(df.iloc[rng.integers(0, len(df), len(df))])["welfare_per_round"] for _ in range(B_)]
    point["welfare_ci"] = np.percentile(boots, [2.5, 97.5]).tolist()
    return point


def table_for_static(mech: B.Mech, S: int, pr: B.Prepared):
    K_of = np.full(S, mech.K)
    forced = np.zeros(S, bool) if mech.M is None else (pr.tau >= mech.M)
    allowed = pr.tau >= mech.m
    return K_of, forced & (pr.tau >= 1), allowed & (pr.tau >= 1)


# ----- main --------------------------------------------------------------------------------


def main():
    par = load_params()
    pr = PR()
    S = pr.out.shape[1]
    report = {"params": {k: v for k, v in par.items() if k != "mixture"}}
    zero = {"c_C": 0.0, "c_I": 0.0, "c_K": 0.0}

    # FB reference (stationary)
    fbq = fb_policy(pr)
    fbm = B.summarize_policy(pr, fbq, np.broadcast_to(fbq, pr.out.shape).copy(), B.Mech(K=1), B.fb_need(pr))
    report["first_best"] = fbm
    fbw = fbm["welfare_per_round"]

    # A. static grid
    t0 = time.time()
    grid = static_grid(par)
    if SMOKE:
        grid = [g for g in grid if (g[0].m == 1 and g[0].M in (None, 8)) or g[2] in ("HS", "FI")][:30]
    rows = run_parallel(grid)
    st = pd.DataFrame(rows)
    st["efficiency_vs_FB"] = st.welfare_per_round / fbw
    st.to_csv(OUT / "static_mechanisms.csv", index=False)
    report["static_secs"] = time.time() - t0
    best_by_family = st.loc[st.groupby(["family", "info"]).welfare_per_round.idxmax()].sort_values("welfare_per_round", ascending=False)
    best_by_family.to_csv(OUT / "static_best_by_family.csv", index=False)
    report["static_best_by_family"] = best_by_family[["family", "label", "info", "welfare_per_round", "efficiency_vs_FB",
                                                       "team_coord_rate", "missed_coord_rate", "false_coord_rate"]].round(4).to_dict("records")
    base_cells = st[(st.m == 1) & st.M.isna() & st.K.isin([1, 4]) & ~st.HS]
    report["simulator_base_rules"] = base_cells[["label", "welfare_per_round", "team_coord_rate", "individual_coord_rate",
                                                 "vote_conversion", "missed_coord_rate", "false_coord_rate", "mean_backlog"]].round(4).to_dict("records")

    # B. adaptive orchestrator (sees issues)
    menu = action_menu(par)
    pol, W, _ = policy_iteration(menu, zero)
    adm, adp, adq = mixed_summary(menu, pol)
    adm["efficiency_vs_FB"] = adm["welfare_per_round"] / fbw
    report["adaptive_exact"] = adm
    np.save(OUT / "adaptive_policy_actions.npy", pol)
    # public-only and private-only menus (is disclosure part of the gain?)
    for info in INFOS:
        sub = [u for u in menu if u[0].info == info]
        p2, _, _ = policy_iteration(sub, zero)
        m2, _, _ = mixed_summary(sub, p2)
        report[f"adaptive_exact_{info}_only"] = {**m2, "efficiency_vs_FB": m2["welfare_per_round"] / fbw}
    # consistent (anticipating) members
    pol_c, mc, hist = consistent_orchestrator(par, menu, pol, zero)
    report["adaptive_consistent_members"] = {**mc, "efficiency_vs_FB": mc["welfare_per_round"] / fbw, "iterations": hist[-1]}
    # Q-learning and ADP
    pol_q, curve = q_learning(menu, zero, rounds=200_000 if SMOKE else 3_000_000)
    mq, _, _ = mixed_summary(menu, pol_q)
    report["q_learning"] = {**mq, "efficiency_vs_FB": mq["welfare_per_round"] / fbw, "learning_curve": curve}
    pol_a, w_adp = linear_adp(menu, zero)
    ma, _, _ = mixed_summary(menu, pol_a)
    report["linear_adp"] = {**ma, "efficiency_vs_FB": ma["welfare_per_round"] / fbw, "weights": w_adp}

    # policy structure: action by (team issues, members with issues, tau) in visited states
    occ = B.occupancy(pr, adq)
    labels = np.array([u[0].label for u in menu])
    struct = pd.DataFrame({"team_issues": pr.own.sum(0), "with_issue": (pr.own > 0).sum(0), "tau": pr.tau,
                           "action": labels[pol], "K": np.array([u[0].K for u in menu])[pol],
                           "public": np.array([u[0].info == "public" for u in menu])[pol], "occ": occ})
    struct = struct[struct.tau >= 1]
    sstruct = struct.groupby(["team_issues", "with_issue"]).apply(
        lambda g: pd.Series({"occ": g.occ.sum(), "mean_K": np.average(g.K, weights=g.occ + 1e-15),
                             "public_share": np.average(g.public, weights=g.occ + 1e-15),
                             "modal_action": g.groupby("action").occ.sum().idxmax()}), include_groups=False)
    sstruct = sstruct[sstruct.occ > 1e-4]
    sstruct.to_csv(OUT / "adaptive_policy_structure.csv")
    tstruct = struct.groupby(["tau"]).apply(lambda g: pd.Series({"occ": g.occ.sum(), "mean_K": np.average(g.K, weights=g.occ + 1e-15),
                                                                 "public_share": np.average(g.public, weights=g.occ + 1e-15)}), include_groups=False)
    tstruct.to_csv(OUT / "adaptive_policy_by_tau.csv")

    # C. issue-blind time switching
    ts = time_switch_search(menu, zero).sort_values("welfare_per_round", ascending=False)
    ts.to_csv(OUT / "time_switch_rules.csv", index=False)
    report["time_switch_best"] = ts.head(5).round(4).to_dict("records")

    # D. test-set simulation of the main policies
    best_static = st.loc[st.welfare_per_round.idxmax()]
    sims = {}

    def mech_from_row(r):
        return B.Mech(K=int(r.K), m=int(r.m), M=None if pd.isna(r.M) else int(r.M), info=r["info"],
                      voters=(0,) if r.HS else None)

    static_to_sim = {"PC-private": B.Mech(1, info="private"), "PC-public": B.Mech(1, info="public"),
                     "PP-private": B.Mech(4, info="private"), "PP-public": B.Mech(4, info="public"),
                     f"best static ({best_static.label})": mech_from_row(best_static)}
    fi_best = st[st.family == "FI"].sort_values("welfare_per_round").iloc[-1]
    static_to_sim[f"best FI ({fi_best.label})"] = mech_from_row(fi_best)
    for name, mech in static_to_sim.items():
        p, q, _ = solve_static(mech, params_for(par, mech))
        if mech.voters is not None:
            p = p.copy()
            p[1:] = 0.0  # only the decider's vote counts; simulate it alone
        sims[name] = sim_metrics(simulate(p, table_for_static(mech, S, pr)))
    Ks = np.array([u[0].K for u in menu])
    for name, pl in {"adaptive (exact DP)": pol, "adaptive (Q-learning)": pol_q, "adaptive (linear ADP)": pol_a}.items():
        p = np.stack([u[1] for u in menu])[pl, :, np.arange(S)].T
        sims[name] = sim_metrics(simulate(p, (Ks[pl], np.zeros(S, bool), pr.tau >= 1)))
    bts = ts.iloc[0]
    by = {(u[0].K, u[0].info): k for k, u in enumerate(menu)}
    pl = np.where(pr.tau < bts.switch_tau, by[(bts.K_before, bts["info"])], by[(bts.K_after, bts["info"])])
    p = np.stack([u[1] for u in menu])[pl, :, np.arange(S)].T
    sims[f"time switch K{bts.K_before}->K{bts.K_after} at tau {bts.switch_tau} ({bts['info']})"] = sim_metrics(
        simulate(p, (Ks[pl], np.zeros(S, bool), pr.tau >= 1)))
    fbp = np.broadcast_to(fbq, pr.out.shape).copy()
    sims["first best"] = sim_metrics(simulate(fbp, (np.full(S, 1), np.zeros(S, bool), pr.tau >= 1)))
    simdf = pd.DataFrame(sims).T
    simdf.to_csv(OUT / "test_set_simulation.csv")
    report["test_set_simulation"] = simdf.drop(columns="welfare_ci").astype(float).round(4).to_dict("index")
    report["test_set_welfare_ci"] = simdf.welfare_ci.to_dict()

    # E. robustness
    rob = []

    def run_case(name, **kw):
        sc = kw.pop("scenario", "interp")
        mn = action_menu(par, sc, **kw)
        pl, _, _ = policy_iteration(mn, zero)
        m, _, _ = mixed_summary(mn, pl)
        statics = {}
        for (mech, p_, q_, ev_) in mn:
            statics[mech.label] = B.summarize_policy(pr, q_, p_, mech, B.fb_need(pr), ev=ev_)["welfare_per_round"]
        bst = max(statics, key=statics.get)
        rob.append({"case": name, "adaptive_welfare": m["welfare_per_round"], "best_static_vote_rule": bst,
                    "best_static_welfare": statics[bst], "PC-public": statics["K1-pub"], "PP-public": statics["K4-pub"],
                    "PC-private": statics["K1-pri"], "PP-private": statics["K4-pri"],
                    "adaptive_gain_over_best_static": m["welfare_per_round"] - statics[bst],
                    "adaptive_share_K1": m["share_K1"], "adaptive_public_share": m["public_share"]})

    run_case("main")
    if SMOKE:
        common.save_json(report, OUT / "task3_summary_smoke.json")
    run_case("alpha low (CI)", alpha=par["alpha_ci"][0])
    run_case("alpha high (CI)", alpha=par["alpha_ci"][1])
    run_case("lambda low (CI)", lam=par["lambda_ci"][0])
    run_case("lambda high (CI)", lam=par["lambda_ci"][1])
    run_case("K2/K3 intercept PC-like", scenario="PC-like")
    run_case("K2/K3 intercept PP-like", scenario="PP-like")
    run_case("no tau=1 artefact (prompt fixed)", b_tau1=0.0)
    run_case("selfish members (alpha=0)", alpha=0.0)
    run_case("team-welfare members (alpha=1)", alpha=1.0)
    mix = par.get("mixture")
    if mix:
        best = min(mix, key=lambda r: r["bic"])
        if best["K"] > 1:
            from itertools import product
            cls = best["classes"]
            shares = np.array([c_["share"] for c_ in cls])
            comp_w = {}
            for combo in product(range(len(cls)), repeat=4):
                key = tuple(sorted(combo))
                comp_w[key] = comp_w.get(key, 0.0) + float(np.prod(shares[list(combo)]))
            for key, wgt in comp_w.items():
                if wgt < 0.01:
                    continue

                def tp(mech, key=key):
                    al = np.array([cls[k]["alpha"] for k in key])
                    la = np.array([cls[k]["lambda"] for k in key])
                    # class intercept: class b0 for PC-private plus the class's own cell shift
                    cell = ("PC" if mech.K == 1 or mech.voters else "PP" if mech.K == 4 else None)
                    def b0k(k):
                        shifts = {"PC-private": 0.0, **cls[k]["cell_shifts"]}
                        pc = cls[k]["b0_PC_private"] + shifts[f"PC-{mech.info}"]
                        pp_ = cls[k]["b0_PC_private"] + shifts[f"PP-{mech.info}"]
                        if cell == "PC":
                            return pc
                        if cell == "PP":
                            return pp_
                        w_ = (mech.K - 1) / 3
                        return (1 - w_) * pc + w_ * pp_
                    return qre.Params(al, la, np.array([b0k(k) for k in key]), 0.0)
                run_case(f"latent-class team {key} (weight {wgt:.2f})", team_params=tp)
    robdf = pd.DataFrame(rob)
    robdf.to_csv(OUT / "robustness.csv", index=False)
    report["robustness"] = robdf.round(4).to_dict("records")

    # operating costs and reward shaping (scenarios)
    cost_rows = []
    for cC in (0.0, 0.5, 1.0):
        for cI in (0.0, 0.05, 0.1):
            for cK in (0.0, 0.02):
                cc = {"c_C": cC, "c_I": cI, "c_K": cK}
                st_net = st.apply(lambda r: r.welfare_per_round - cC * r.team_coord_rate - cI * (r["info"] == "public")
                                  - cK * ((r.K not in (1, 4)) or r.m > 1 or not pd.isna(r.M)), axis=1)
                ib = st_net.idxmax()
                pl, _, _ = policy_iteration(menu, cc)
                m, _, _ = mixed_summary(menu, pl)
                cost_rows.append({"c_C": cC, "c_I": cI, "c_K": cK, "best_static": st.label[ib], "best_static_net": st_net[ib],
                                  "adaptive_net": net_value(m, menu, cc, pl), "adaptive_public_share": m["public_share"],
                                  "adaptive_meeting_rate": m["team_coord_rate"]})
    pd.DataFrame(cost_rows).to_csv(OUT / "operating_cost_scenarios.csv", index=False)
    report["operating_cost_scenarios"] = pd.DataFrame(cost_rows).round(4).to_dict("records")

    shaping = []
    for info in INFOS:
        for K in (1, 4):
            for th in (0.0, 0.5, 1.0):
                mech = B.Mech(K=K, info=info, theta=th)
                r = static_row((mech, params_for(par, mech), "shaping"))
                shaping.append(r)
    pd.DataFrame(shaping).to_csv(OUT / "reward_shaping_scenario.csv", index=False)
    report["reward_shaping_scenario"] = pd.DataFrame(shaping)[["label", "welfare_per_round", "team_coord_rate",
                                                               "missed_coord_rate", "false_coord_rate"]].round(4).to_dict("records")

    common.save_json(report, OUT / "task3_summary.json")
    figures(st, struct, curve, simdf, fbw, sstruct, tstruct)
    print("task3 done")


def figures(st, struct, curve, simdf, fbw, sstruct, tstruct):
    fig, axes = plt.subplots(2, 4, figsize=(13, 5.8), sharex=True, sharey=True)
    Ms = [None, 4, 5, 6, 7, 8, 10, 12]
    for r_, info in enumerate(INFOS):
        for c_, K in enumerate((1, 2, 3, 4)):
            g = st[(st.K == K) & (st["info"] == info) & ~st.HS & (st.family != "FI")]
            grid = np.full((6, len(Ms)), np.nan)
            for _, r in g.iterrows():
                j = Ms.index(None if pd.isna(r.M) else int(r.M))
                grid[int(r.m) - 1, j] = r.welfare_per_round / fbw
            ax = axes[r_, c_]
            im = ax.imshow(grid, vmin=0.85, vmax=1.0, cmap="viridis", origin="lower", aspect="auto")
            ax.set_title(f"K={K}, {info}", fontsize=8)
            ax.set_xticks(range(len(Ms)), ["-" if m is None else m for m in Ms], fontsize=7)
            ax.set_yticks(range(6), range(1, 7), fontsize=7)
            if r_ == 1:
                ax.set_xlabel("M (forced meeting at tau >= M)", fontsize=7)
            if c_ == 0:
                ax.set_ylabel("m (min. rounds before a vote counts)", fontsize=7)
    fig.colorbar(im, ax=axes, shrink=0.7, label="efficiency vs first best")
    fig.savefig(OUT / "figures" / "fig1_static_mechanism_grid.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    piv = sstruct.reset_index().pivot_table(index="with_issue", columns="team_issues", values="mean_K")
    im = ax[0].imshow(piv.values, origin="lower", cmap="coolwarm", vmin=1, vmax=4, aspect="auto")
    ax[0].set_xticks(range(piv.shape[1]), piv.columns)
    ax[0].set_yticks(range(piv.shape[0]), piv.index)
    ax[0].set(xlabel="team unresolved issues", ylabel="members with issues", title="Adaptive policy: chosen K (occupancy-weighted)")
    fig.colorbar(im, ax=ax[0], label="K")
    ax[1].plot(tstruct.index, tstruct.mean_K, "o-", label="mean K")
    ax2 = ax[1].twinx()
    ax2.plot(tstruct.index, tstruct.public_share, "s--", color="tab:orange", label="public share")
    ax[1].set(xlabel="tau", ylabel="mean K", title="Adaptive policy by tau")
    ax2.set_ylabel("share public")
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig2_adaptive_policy_structure.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 3.4))
    c = pd.DataFrame(curve)
    ax.semilogx(c.simulated_rounds, c.welfare_per_round / fbw, "o-", label="tabular Q-learning (greedy policy)")
    ax.axhline(simdf.loc["adaptive (exact DP)", "welfare_per_round"] / fbw, color="k", ls="--", lw=0.8, label="exact DP (simulated)")
    ax.set(xlabel="simulated team rounds", ylabel="efficiency vs first best", title="Learning the orchestrator policy")
    ax.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig3_q_learning_curve.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.8))
    t = simdf.copy()
    eff = t.welfare_per_round.astype(float) / float(t.loc["first best", "welfare_per_round"])
    ci = np.array(t.welfare_ci.tolist()) / float(t.loc["first best", "welfare_per_round"])
    ax.barh(range(len(t)), eff, xerr=[eff - ci[:, 0], ci[:, 1] - eff], color="#4c72b0")
    ax.set_yticks(range(len(t)), t.index, fontsize=7)
    ax.set_xlim(0.8, 1.02)
    ax.set_xlabel("welfare / first best (1,000 test episodes, 95% CI)")
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig4_test_set_comparison.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
