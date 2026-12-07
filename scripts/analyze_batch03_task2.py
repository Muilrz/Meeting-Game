"""Initial Task 2 fits for batch 03. Run with PYTHONPATH=src."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from meeting_game.runner import load_episode


ROOT = Path(__file__).resolve().parents[1]
CELLS = ("PC-private", "PC-public", "PP-private", "PP-public")
X_MAX = 6


def value_gaps(n, delta, p, decay, v):
    """Expected individual value of a current meeting vs production."""
    shape = (X_MAX + 1,) * n
    issues = np.indices(shape)
    payoff = np.moveaxis(v * decay ** issues, 0, -1)
    successor = np.minimum(np.arange(X_MAX + 1) + 1, X_MAX)
    zero = (0,) * n

    def after_production(values):
        for axis in range(n):
            values = (1 - p) * values + p * np.take(values, successor, axis=axis)
        return payoff + delta * values

    def solve(rule):
        values = np.zeros_like(payoff)
        if rule == "PC":
            meets = np.any(issues > 0, axis=0)
        elif rule == "PP":
            meets = np.all(issues > 0, axis=0)
        for _ in range(3000):
            produce = after_production(values)
            coordinate = delta * values[zero]
            if rule == "FB":
                meets = coordinate.sum() >= produce.sum(axis=-1)
            update = np.where(meets[..., None], coordinate, produce)
            if np.max(np.abs(values - update)) < 1e-11:
                values = update
                break
            values = update
        else:
            raise RuntimeError(f"{rule} continuation failed to converge")
        return delta * values[zero] - after_production(values), float(values[zero].sum())

    solved = {rule: solve(rule) for rule in ("FB", "PC", "PP")}
    return {rule: val[0] for rule, val in solved.items()}, {rule: val[1] for rule, val in solved.items()}


def read_data(cfg, gap, decision_metadata=None):
    raw = ROOT / cfg["output_dir"] / cfg["run_id"]
    rows, round_info = [], []
    for cell, name in enumerate(CELLS):
        rule = name.split("-")[0]
        for seed in range(cfg["episodes"]):
            path = raw / name / "en_v1" / f"ep{seed:04}.jsonl"
            start, rounds, calls = load_episode(path)
            assert tuple(start["seed"]) == (cfg["base_seed"], seed)
            by_period = {}
            for call in calls:
                by_period.setdefault(call["period"], []).append(call)
            for r in rounds:
                if r.tau == 0:
                    assert r.period not in by_period
                    continue
                calls = sorted(by_period[r.period], key=lambda c: c["member"])
                assert [c["member"] for c in calls] == list(range(4))
                if not all(c["action_valid"] for c in calls):
                    continue
                x = tuple(np.minimum(r.issues, X_MAX))
                g_fb, g_eq = gap["FB"][x], gap[rule][x]
                rid = len(round_info)
                productivity = float((cfg["env"]["v"] * cfg["env"]["decay"] ** r.issues).sum())
                round_info.append((cell, int(r.outcome), r.welfare, productivity))
                for member, call in enumerate(calls):
                    y = int(call["action"] == "COORDINATE")
                    assert y == r.votes[member]
                    if decision_metadata is not None:
                        decision_metadata.append({
                            "call_id": call["call_id"], "period": r.period,
                            "member": member, "issues": r.issues.tolist(),
                        })
                    others_vote = int(r.votes.sum()) - y
                    pivotal = int(others_vote == (0 if rule == "PC" else 3))
                    others_with_issue = int(np.count_nonzero(r.issues)) - int(r.issues[member] > 0)
                    rows.append((cell, seed, rid, y, min(r.issues[member], X_MAX),
                                 others_with_issue, r.tau, pivotal,
                                 g_fb[member], g_fb.sum(), g_eq[member], g_eq.sum()))
    return np.asarray(rows), np.asarray(round_info)


def projection_index(cell, own, others, tau):
    own_bucket = np.minimum(own, 2)
    tau_bucket = np.digitize(tau, (3, 7, 15))
    group = cell * 3 + own_bucket
    seen = np.where(cell % 2 == 1, others, 0)
    return (group * 4 + tau_bucket) * 4 + seen


def fit_projections(rows, train):
    """Learn values and pivotal frequencies from a training split."""
    cell, _, _, _, own, others, tau, pivotal = rows[:, :8].astype(int).T
    fine = projection_index(cell, own, others, tau)
    group = fine // 16
    count = np.bincount(group[train], minlength=12)
    fine_count = np.bincount(fine[train], minlength=192)

    def smoothed(values):
        prior = np.array([values[train & (cell == k)].mean() for k in range(4)])
        total = np.bincount(group[train], weights=values[train], minlength=12)
        means = (total + 8 * np.repeat(prior, 3)) / (count + 8)
        fine_total = np.bincount(fine[train], weights=values[train], minlength=192)
        return (fine_total + 12 * np.repeat(means, 16)) / (fine_count + 12)

    return smoothed(pivotal), np.stack([smoothed(values) for values in rows[:, 8:].T], axis=1)


def feature_design(rows, projection):
    """Evaluate fitted feature projections on observed or simulated states."""
    cell, _, _, _, own, others, tau, _ = rows[:, :8].astype(int).T
    raw_gaps = rows[:, 8:]
    intercepts = np.eye(4)[cell]
    visible_others = others * (cell % 2)
    state = np.concatenate([
        intercepts, intercepts * (own > 0)[:, None], intercepts * (own >= 2)[:, None],
        intercepts * np.log1p(tau)[:, None], intercepts[:, [1, 3]] * visible_others[:, None],
    ], axis=1)
    fine = projection_index(cell, own, others, tau)
    pivot_table, value_table = projection
    pivot = pivot_table[fine]
    visible_gaps = np.where(cell[:, None] % 2 == 1, raw_gaps, value_table[fine])
    fb = visible_gaps[:, :2]
    designs = {
        "visible_state_baseline": state,
        "full_state_FB_structure": np.column_stack([intercepts, raw_gaps[:, :2]]),
        "visible_information_FB_structure": np.column_stack([intercepts, fb]),
        "visible_information_EQ_structure": np.column_stack([intercepts, visible_gaps[:, 2:]]),
        "visible_information_FB_with_pivotality": np.column_stack([intercepts, fb * pivot[:, None]]),
    }
    return designs, pivot, visible_gaps


def features(rows, train):
    return feature_design(rows, fit_projections(rows, train))[0]



def expit(z):
    return 1 / (1 + np.exp(-np.clip(z, -700, 700)))


def fit(x, y):
    """Numerically stable Newton iterations with backtracking."""
    b = np.zeros(x.shape[1])
    for _ in range(90):
        z = x @ b
        p = expit(z)
        gradient = x.T @ (y - p)
        if np.max(np.abs(gradient)) < 2e-7:
            return b
        info = (x.T * (p * (1-p))) @ x
        step = np.linalg.solve(info, gradient)
        loss = np.sum(np.logaddexp(0, z) - y*z)
        scale = 1.
        for _ in range(35):
            updated = b + scale * step
            z = x @ updated
            if np.sum(np.logaddexp(0, z) - y*z) <= loss + 1e-10:
                b = updated
                break
            scale /= 2
        else:
            raise RuntimeError("Logit line search failed")
    raise RuntimeError("Logit failed to converge")


def constrained(x, y, unbounded):
    """Profile the edges and corner of the two nonnegative slope constraints."""
    if np.all(unbounded[-2:] >= 0):
        return unbounded
    candidates = []
    for cols in ([0,1,2,3,4],[0,1,2,3,5],[0,1,2,3]):
        b = np.zeros(x.shape[1])
        b[cols] = fit(x[:,cols], y)
        if np.all(b[-2:] >= 0):
            z = x @ b
            candidates.append((np.sum(np.logaddexp(0,z)-y*z),b))
    return min(candidates, key=lambda choice:choice[0])[1]


def cluster_cov(x, y, b, seed):
    prob = expit(x @ b)
    bread = np.linalg.inv((x.T * (prob * (1-prob))) @ x)
    scores = np.vstack([x[seed == s].T @ (y[seed == s]-prob[seed == s]) for s in np.unique(seed)])
    g, n, k = len(scores), len(y), x.shape[1]
    return (g/(g-1))*((n-1)/(n-k))*bread @ (scores.T @ scores) @ bread


def structural_params(b):
    pi, team = b[-2:]
    lam = pi + team
    return {
        "beta_pi": float(pi), "beta_W": float(team), "lambda": float(lam),
        "alpha": float(team/lam) if min(pi,team) >= 0 and lam > 0 else None,
    }


def calibration(pred, y, rounds):
    pred = np.clip(pred,1e-12,1-1e-12)
    vote_prob = pred.reshape((-1,4))
    pc = rounds[:,0] <= 1
    meeting_prob = np.where(pc,1-np.prod(1-vote_prob,axis=1),np.prod(vote_prob,axis=1))
    by_cell = {}
    for i,cell in enumerate(CELLS):
        take = rounds[:,0] == i
        by_cell[cell] = {
            "observed_vote_C": float(y.reshape((-1,4))[take].mean()),
            "predicted_vote_C": float(vote_prob[take].mean()),
            "observed_meeting": float(rounds[take,1].mean()),
            "predicted_meeting": float(meeting_prob[take].mean()),
            "observed_output_per_eligible_round": float(rounds[take,2].mean()),
            "predicted_output_per_eligible_round": float(((1-meeting_prob[take])*rounds[take,3]).mean()),
        }
    return {
        "vote_log_loss": float(np.mean(-y*np.log(pred)-(1-y)*np.log1p(-pred))),
        "vote_brier": float(np.mean((y-pred)**2)),
        "meeting_brier_independent_votes": float(np.mean((rounds[:,1]-meeting_prob)**2)),
        "by_cell": by_cell,
    }


def main():
    cfg = yaml.safe_load((ROOT / "configs/main_luna_en_v1.yaml").read_text(encoding="utf-8"))
    gap, start_values = value_gaps(**cfg["env"])
    rows, rounds = read_data(cfg, gap)
    _, seed, rid, y = rows[:, :4].astype(int).T
    assert np.array_equal(rid,np.repeat(np.arange(len(rounds)),4))
    all_rows = np.ones(len(y),dtype=bool)
    scores = {}
    predicted = {}
    fold_seed_groups = np.random.default_rng(20261205).permutation(np.unique(seed)).tolist()
    for fold in np.array_split(fold_seed_groups,6):
        test = np.isin(seed,fold)
        for name, x in features(rows,~test).items():
            b = fit(x[~test],y[~test])
            predicted.setdefault(name,np.zeros(len(y)))[test] = expit(x[test] @ b)
            if name != "visible_state_baseline":
                nonnegative = constrained(x[~test], y[~test], b)
                predicted.setdefault(name+"_constrained",np.zeros(len(y)))[test] = expit(x[test] @ nonnegative)
    for name, x in features(rows,all_rows).items():
        b = fit(x,y)
        model = {"held_out":calibration(predicted[name],y,rounds)}
        if name != "visible_state_baseline":
            model["unconstrained"] = structural_params(b)
            cov = cluster_cov(x,y,b,seed)
            covariance = cov[-2:,-2:]
            slopes = b[-2:]
            lam = slopes.sum()
            model["unconstrained"]["unrestricted_alpha_ratio_diagnostic"] = float(slopes[1]/lam) if lam else None
            model["cluster_standard_errors"] = {
                "beta_pi":float(np.sqrt(covariance[0,0])),
                "beta_W":float(np.sqrt(covariance[1,1])),
                "lambda":float(np.sqrt(covariance.sum())),
            }
            if model["unconstrained"]["alpha"] is not None:
                grad = np.array([-slopes[1], slopes[0]])/lam**2
                model["cluster_standard_errors"]["alpha_delta_method"] = float(np.sqrt(grad @ covariance @ grad))
            model["constrained"] = structural_params(constrained(x,y,b))
            model["constrained_held_out"] = calibration(predicted[name+"_constrained"],y,rounds)
            within = x[:, -2:] - np.vstack([x[rows[:,0]==i,-2:].mean(axis=0) for i in range(4)])[rows[:,0].astype(int)]
            model["value_gap_correlation_within_cells"] = float(np.corrcoef(within.T)[0,1])
        scores[name] = model
    result = {
        "run_id":cfg["run_id"], "eligible_individual_decisions":len(y), "eligible_team_rounds":len(rounds),
        "paired_seeds":len(set(seed)), "held_out_seed_folds":[x.tolist() for x in np.array_split(fold_seed_groups,6)],
        "continuation_value_from_empty_team_state":start_values, "models":scores,
        "method":[
            "Common slopes and four condition-specific intercepts. Team welfare is summed across four members and both gaps are in discounted output units.",
            "Matrix-free dynamic evaluation of first-best and calibrated rule-equilibrium continuation with a cap of 6 issues. Equilibrium continuation uses the documented own-issue vote policy.",
            "For information-compatible models, private gaps are projected on own severity and elapsed rounds using training data. Public gaps use the visible full state.",
            "Pivotality sensitivity multiplies gaps by a smoothed, observed training-cell frequency of zero other C votes in PC or three in PP. This is a behavioral proxy, not a measured subjective belief.",
            "Cluster standard errors group the four conditions by common seed and are conditional on constructed features. Boundary constrained estimates are not given ordinary Wald intervals.",
            "Hold-out predictions use six groups of common seed IDs. Team outcomes assume conditional independence of predicted votes and use the realized eligible state. No dynamic refitting or simulation is included.",
        ],
    }
    (ROOT/"results/tables/batch03_task2_initial.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for name,model in scores.items():
        print(name, round(model["held_out"]["vote_log_loss"],4), round(model["held_out"]["meeting_brier_independent_votes"],4),
              model.get("unconstrained"), model.get("constrained"), model.get("value_gap_correlation_within_cells"))
    print(start_values, len(y), len(rounds))


if __name__ == "__main__":
    main()
