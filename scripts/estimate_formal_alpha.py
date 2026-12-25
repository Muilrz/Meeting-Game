"""Public-goal alpha estimates. Read only complete formal logs. No API calls.

Fit a ridge first-stage voting model for each rule on the three goals pooled,
solve the stochastic-policy value equations, then fit separate goal logits.
Bootstrap the paired path index, refitting both stages on each draw.
"""
import argparse
import json
import os
import sys
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
import yaml

from check_formal_public import CONFIG, GOAL, K, ROOT
from meeting_game.runner import specs_from_config

# Use the project's existing dynamic program without loading the batch 03 data.
sys.path.insert(0, str(ROOT / "claude_analysis"))
import behavior_dp as dp

GOALS = ("N", "S", "T")
RULES = (1, 2, 4)


def decisions():
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg["output_dir"] = ROOT / cfg["output_dir"]
    records = []
    for spec in specs_from_config(cfg):
        for e in range(cfg["episodes"]):
            with spec.episode_path(e).open(encoding="utf-8") as f:
                for call in map(json.loads, f):
                    if call["type"] != "call" or not call["action_valid"]:
                        continue
                    i = call["member"]
                    own = call["issues"][i]
                    # Member exchangeability in the common-value model: place focal voter first.
                    others = sorted(x for j, x in enumerate(call["issues"]) if j != i)
                    records.append((GOAL[spec.prompt_version], K[spec.rule], e, call["tau"],
                                    own, *others, int(call["action"] == "COORDINATE")))
    cols = ["goal", "k", "path", "tau", "own", "x1", "x2", "x3", "vote"]
    return pd.DataFrame(records, columns=cols), cfg


def logit(x, y, weights, ridge=0.0):
    """Weighted binomial logistic regression; y is a proportion, weights are trial counts."""
    scale = weights.sum()
    if scale <= 0:
        raise ValueError("No training votes")
    weights = weights / scale

    def objective(beta):
        z = x @ beta
        ll = weights @ (np.logaddexp(0, z) - y*z) + ridge * (beta @ beta) / 2
        return ll, x.T @ (weights * (expit(z)-y)) + ridge * beta

    fit = minimize(objective, np.zeros(x.shape[1]), jac=True, method="BFGS",
                   options={"gtol": 1e-8, "maxiter": 350})
    if not fit.success and np.max(np.abs(fit.jac)) > 1e-6:
        raise RuntimeError(fit.message)
    return fit.x


def features(own, affected, total, tau):
    # Same public feature set and reference categories as batch 03.
    tbin = np.searchsorted([1, 2, 4, 7, 11], np.maximum(1, tau))
    at_least_one = (own > 0)
    return np.stack([np.ones_like(own), *[np.minimum(own, 3) == j for j in (1, 2, 3)],
                     *[tbin == j for j in range(1, 6)],
                     *[affected == j for j in (1, 2, 3)],
                     at_least_one*np.minimum(tau, 20)/10,
                     *[at_least_one & (affected == j) for j in (1, 2, 3)],
                     np.minimum(total, 8)], axis=-1).astype(float)


class Fit:
    def __init__(self, votes, npaths):
        self.pr = dp.prepare(dp.space(15))
        pr = self.pr
        self.grid = features(pr.own, pr.oth_with, pr.oth_total, pr.tau[None, :].repeat(4, axis=0))
        self.npaths = npaths
        by = ["goal", "k", "tau", "own", "x1", "x2", "x3"]
        # Reduce identical observations without losing path multiplicities for paired bootstrap.
        group = votes.groupby(by, sort=True)
        d = group.size().reset_index(name="count")
        self.d = d
        self.path_counts = np.zeros((len(d), npaths))
        self.path_yes = np.zeros_like(self.path_counts)
        index = group.ngroup().to_numpy(), votes.path.to_numpy()
        np.add.at(self.path_counts, index, 1)
        np.add.at(self.path_yes, index, votes.vote.to_numpy())
        self.goal = d.goal.to_numpy()
        self.k = d.k.to_numpy()
        self.first = d.tau.to_numpy() == 1
        xs = d[["own", "x1", "x2", "x3"]].to_numpy()
        self.idx = dp.state_index(pr, xs, d.tau.to_numpy())
        self.x = features(xs[:, 0], (xs[:, 1:] > 0).sum(1), xs[:, 1:].sum(1), d.tau.to_numpy())
        self.clipped = (xs.max(1) > pr.sp.x_max) | (d.tau.to_numpy() > pr.sp.tau_cap)

    def value(self, pmeet):
        dpi, dw = dp.gains(self.pr, dp.evaluate(self.pr, pmeet))
        return np.column_stack((dpi[0, self.idx], (dw-dpi[0])[self.idx]))

    def estimate(self, weights, rules, mode="pooled", test=None):
        counts = self.path_counts @ weights
        yes = self.path_yes @ weights
        observed = yes / np.maximum(counts, 1)
        gains = np.zeros((len(counts), 2))
        if mode == "FB":
            gains = self.value(dp.fb_need(self.pr).astype(float))
        else:
            for k in rules:
                for g in GOALS if mode == "own" else (None,):
                    mask = (self.k == k)
                    if g:
                        mask &= self.goal == g
                    coef = logit(self.x[mask], observed[mask], counts[mask], ridge=1e-4)
                    p = expit(self.grid @ coef)
                    p[:, self.pr.tau == 0] = 0
                    val = self.value(dp.team_meet_prob(self.pr, p, dp.Mech(K=k)))
                    gains[mask] = val[mask]
        # One intercept per threshold; separate goal-specific first-vote effects.
        design = np.column_stack([*[self.k == k for k in rules], self.first, gains])
        result = {}
        for g in GOALS:
            sub = (self.goal == g) & np.isin(self.k, rules)
            use = sub & (counts > 0)
            beta = logit(design[use], observed[use], counts[use])
            lam, b_other = beta[-2:]
            alpha = b_other/lam if lam > 1e-6 else np.nan
            result[g] = dict(alpha=alpha, sensitivity=lam, votes=int(counts[use].sum()),
                             conflict=int(counts[use & (gains.prod(axis=1) < 0)].sum()),
                             clipped=int(counts[use & self.clipped].sum()),
                             boundary=not (0 < alpha < 1))
            if test is not None:
                n = self.path_counts[sub] @ test
                hits = self.path_yes[sub] @ test
                z = design[sub] @ beta
                result[g].update(heldout=int(n.sum()), loss=n @ np.logaddexp(0, z) - hits @ z)
        return result


def parameters(result):
    a = {g: result[g]["alpha"] for g in GOALS}
    return {**{f"alpha_{g}": v for g, v in a.items()},
            **{f"lambda_{g}": result[g]["sensitivity"] for g in GOALS},
            "N-S": a["N"] - a["S"], "T-N": a["T"] - a["N"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=400)
    args = parser.parse_args()
    data, cfg = decisions()
    out = ROOT / "results" / cfg["run_id"]
    out.mkdir(parents=True, exist_ok=True)
    fit = Fit(data, cfg["episodes"])
    full = np.ones(fit.npaths)
    main_rules = (1, 4)
    primary = fit.estimate(full, main_rules)
    # Secondary diagnostic: omit observations beyond the DP grid and refit both stages.
    within = (data[["own", "x1", "x2", "x3"]].max(axis=1) <= fit.pr.sp.x_max) & (
        data.tau <= fit.pr.sp.tau_cap)
    grid_model = Fit(data.loc[within].reset_index(drop=True), cfg["episodes"])
    pd.DataFrame(grid_model.estimate(full, main_rules)).T.to_csv(out / "alpha_within_grid.csv")
    models = {"PC+PP": primary, "K2": fit.estimate(full, (2,)), "all": fit.estimate(full, RULES),
              "goal_specific": fit.estimate(full, main_rules, "own"),
              "first_best": fit.estimate(full, main_rules, "FB")}
    for k in main_rules:
        models[f"K{k}"] = fit.estimate(full, (k,))
    table = pd.DataFrame([dict(spec=name, goal=g, **row) for name, vals in models.items()
                          for g, row in vals.items()])
    table.to_csv(out / "alpha_models.csv", index=False)
    print(table.to_string(index=False), flush=True)
    # Refit the whole pipeline on training paths. The indicator weights exclude held-out votes.
    folds = []
    for fold, ix in enumerate(np.array_split(np.random.default_rng(77).permutation(fit.npaths), 5)):
        test = np.isin(np.arange(fit.npaths), ix).astype(float)
        for g, result in fit.estimate(full-test, main_rules, test=test).items():
            folds.append(dict(fold=fold, goal=g, **result))
    pd.DataFrame(folds).to_csv(out / "alpha_heldout.csv", index=False)
    point = parameters(primary)
    rng = np.random.default_rng(30002)
    samples = []
    for i in range(args.reps):
        weights = np.bincount(rng.integers(fit.npaths, size=fit.npaths), minlength=fit.npaths)
        try:
            samples.append(parameters(fit.estimate(weights, main_rules)))
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as err:
            print("Failed draw", i, str(err), flush=True)
        if (i+1) % 50 == 0:
            print(f"{i+1}/{args.reps} draws", flush=True)
    if samples:
        boot = pd.DataFrame(samples).replace([np.inf, -np.inf], np.nan)
        boot.to_csv(out / "alpha_draws.csv", index=False)
        ci = pd.DataFrame({"estimate": point, "low": boot.quantile(.025),
                           "high": boot.quantile(.975), "valid": boot.count()})
        ci.to_csv(out / "alpha_intervals.csv")
        print(ci)


if __name__ == "__main__":
    main()
