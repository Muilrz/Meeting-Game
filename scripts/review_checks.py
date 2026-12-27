"""Offline, exploratory checks for the technical report. No model requests."""
import argparse
from pathlib import Path

import formal_synthesis as fs
import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import expit

fa, dp, sa = fs.fa, fs.dp, fs.sa
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "review"
OLD = ROOT / "data" / "raw" / sa.RUNS["batch03"]
PANEL = OUT / "batch03_public_rounds.csv"


def panel(root):
    rows = []
    for rule in ["PC", "PP"]:
        folder = root / (rule + "-public") / "en_v1"
        if len(list(folder.glob("ep*.jsonl"))) != 30:
            raise ValueError(f"Incomplete cell: {folder}")
        for r in sa.read_cell(("sample", "public", folder)):
            if not r["forced"]:
                rows.append([r["k"], r["path"], r["period"], r["tau"],
                             *r["issues"], *r["votes"]])
    return pd.DataFrame(rows, columns="k path period tau x0 x1 x2 x3 y0 y1 y2 y3".split())


def vote_fit(d):
    rows = []
    for k, path, _, t, *xy in d.itertuples(index=False, name=None):
        x = xy[:4]
        for i, y in enumerate(xy[4:]):
            rows.append(["N", k, path, t, x[i], *sorted(x[:i]+x[i+1:]), y])
    return fa.Fit(pd.DataFrame(rows, columns="goal k path tau own x1 x2 x3 vote".split()), 30)


def pivotal(d, fit, batch, method):
    """Actual votes of the other three identify ex-post pivotal opportunities."""
    pr = fit.pr
    for k, cell in d.groupby("k"):
        q = fs.response(fit, k)
        own, total = dp.gains(pr, dp.evaluate(pr, q))
        x = cell[["x0", "x1", "x2", "x3"]].to_numpy()
        y = cell[["y0", "y1", "y2", "y3"]].to_numpy()
        tau = cell.tau.to_numpy()
        keep = (x.max(1) <= pr.sp.x_max) & (tau <= pr.sp.tau_cap)
        idx = dp.state_index(pr, x[keep], tau[keep])
        x, y = x[keep], y[keep]
        deciding = y.sum(1)[:, None] - y == k-1
        eligible = deciding & (x == 0) & (x.max(1)[:, None] > 0)
        conflict = eligible & (own[:, idx].T < 0) & (total[idx, None] > 0)
        a = pd.DataFrame(dict(path=cell.path.to_numpy()[keep],
                              n=conflict.sum(1), yes=(conflict*y).sum(1)))
        yield sa.ci(sa.ratio(a, "yes", "n"), batch=batch, model=method, k=k,
                    paths=a.loc[a.n > 0, "path"].nunique(), n=a.n.sum(), yes=a.yes.sum())


def bridge(fit):
    """Project Task 2 slopes onto the three public voting rules, then freeze responses."""
    pr = fit.pr
    count = fit.path_counts.sum(1)
    yes = fit.path_yes.sum(1)
    gains, design = {}, np.zeros((len(count), 2))
    for k in fs.KS:
        q = fs.response(fit, k)
        own, total = dp.gains(pr, dp.evaluate(pr, q))
        gains[k] = (own, total[None, :] - own)
        mask = fit.k == k
        design[mask] = np.column_stack([v[0, fit.idx[mask]] for v in gains[k]])
    train = (fit.goal == "N") & (fit.k != 2)
    x = np.column_stack([fit.k == 1, fit.k == 4, fit.first, design])
    b1, b4, gamma, lam, beta = fa.logit(x[train], yes[train]/count[train], count[train])
    estimates = pd.read_csv(ROOT/"results/or4ai_information/current_estimates.csv", index_col=0)
    for name, value in [("alpha", beta/lam), ("lambda", lam)]:
        np.testing.assert_allclose(value, estimates.loc[name+"|public|N", "estimate"], atol=2e-6)
    # No K2 intercept in Task 2. Calibrate only its overall neutral yes rate.
    m = (fit.goal == "N") & (fit.k == 2)
    z = gamma*fit.first[m] + design[m] @ np.array([lam, beta])
    b2 = brentq(lambda b: count[m] @ expit(b+z) - yes[m].sum(), -50, 50)
    structural, empirical = {}, {}
    for k, intercept in [(1, b1), (2, b2), (4, b4)]:
        own, peer = gains[k]
        p = expit(intercept + gamma*(pr.tau == 1) + lam*own + beta*peer)
        p[:, pr.tau == 0] = 0
        structural[k] = dp.team_meet_prob(pr, p, dp.Mech(K=k))
        empirical[k] = fs.response(fit, k, True)
    high = ((pr.own > 0).sum(0) >= 2) | (pr.own.sum(0) >= 3)

    def output(q):
        return (1-pr.sp.config.delta)*dp.evaluate(pr, q).sum(0)[0]

    rows = []
    for method, q in [("empirical", empirical), ("structural", structural)]:
        y = {f"K{k}": output(q[k]) for k in fs.KS}
        y["state"] = output(np.where(high, q[1], q[4]))
        y["time"] = output(np.where(pr.tau >= 6, q[1], q[2]))
        rows.append(dict(model=method, **y, state_minus_K2=y["state"]-y["K2"],
                         time_minus_K2=y["time"]-y["K2"]))
    base = pd.read_csv(ROOT/"results/formal_synthesis/policies.csv", index_col=0)
    for name in ("K1", "K2", "K4", "state", "time"):
        key = name if name.startswith("K") else "switch_"+name
        np.testing.assert_allclose(rows[0][name], base.loc[key, "output"], atol=2e-6)
    coefs = dict(b1=b1, b2=b2, b4=b4, gamma=gamma, sensitivity=lam, peer=beta,
                 alpha=beta/lam, k2_votes=int(count[m].sum()), k2_yes=int(yes[m].sum()))
    return pd.DataFrame(rows), pd.DataFrame([coefs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        OUT.mkdir(parents=True, exist_ok=True)
    if OLD.exists():
        old = panel(OLD)
        if args.verify:
            pd.testing.assert_frame_equal(old, pd.read_csv(PANEL))
        else:
            old.to_csv(PANEL, index=False, lineterminator="\n")
    else:
        old = pd.read_csv(PANEL)
    new = panel(ROOT/"data/raw"/sa.RUNS["new_public"])
    assert len(old)*4 == 15008 and len(new)*4 == 11864
    pooled = fa.Fit(fa.decisions()[0], 30)
    rows = []
    for label, d in [("batch03", old), ("formal", new)]:
        assert not d.duplicated(["k", "path", "period"]).any()
        rows.extend(pivotal(d, pooled, label, "formal_pooled"))
        rows.extend(pivotal(d, vote_fit(d), label, "within_neutral"))
    rates = pd.DataFrame(rows)
    ref = pd.read_csv(ROOT/"results/formal_synthesis/pivotal.csv")
    for k in [1, 4]:
        m = rates.query("batch == 'formal' and model == 'formal_pooled' and k == @k")
        r = ref.query("goal == 'N' and k == @k")
        for field in ("n", "yes", "paths", "estimate", "low", "high"):
            np.testing.assert_allclose(m[field].values, r[field].values, atol=2e-6)
    output, coef = bridge(pooled)
    for name, table in [("pivotal_batches", rates), ("policy_bridge", output), ("bridge_coef", coef)]:
        dest = OUT/(name+".csv")
        if args.verify:
            pd.testing.assert_frame_equal(table, pd.read_csv(dest), check_dtype=False,
                                          atol=2e-6, rtol=2e-6)
        else:
            table.to_csv(dest, index=False, float_format="%.9f", lineterminator="\n")
        print(table.to_string(index=False))


if __name__ == "__main__":
    main()
