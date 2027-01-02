"""Offline companion to docs/TECHNICAL_REPORT.md. Uses only formal v1 logs.
Run from the project root. --verify compares recomputed tables without writing.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor

import estimate_formal_alpha as fa
import estimate_information as ei
import story_analysis as sa
import numpy as np
import pandas as pd
import yaml

from check_formal_public import audit_episode
from meeting_game.runner import specs_from_config

OUT = fa.ROOT / "results/formal_synthesis"
dp = fa.dp
KS = (1, 2, 4)
SUPPLEMENT = "or4ai_formal_private_k2"


def formal_rounds():
    frames, audit = [], []
    for name in (*ei.CURRENT, SUPPLEMENT):
        conf = yaml.safe_load((fa.ROOT / "configs" / (name + ".yaml")).read_text(encoding="utf8"))
        conf["output_dir"] = fa.ROOT / conf["output_dir"]
        for spec in specs_from_config(conf):
            assert spec.base_seed == 30000 and conf["episodes"] == 30
            folder = spec.episode_path(0).parent
            expected = {spec.episode_path(e) for e in range(30)}
            if set(folder.glob("ep*.jsonl")) != expected:
                raise ValueError(f"Expected exactly 30 complete paths in {folder}")
            for e in range(30):
                audit.append(dict(info=spec.info, **audit_episode(spec, e)))
            frames.extend(sa.read_cell(("new", spec.info, folder)))
    checks = pd.DataFrame(audit)
    new = (checks["info"] == "private") & (checks.k == 2)
    assert len(checks) == 540 and new.sum() == 90 and checks.loc[~new, "calls"].sum() == 88848
    assert checks.groupby("episode").length.nunique().eq(1).all()
    assert checks[["invalid", "parse_fail", "model_mismatch"]].sum().sum() == 0
    d = pd.DataFrame(frames)
    d["loss"] = d.early_loss + d.miss_loss
    d["n_yes"] = d.votes.map(sum)
    d["n_hit"] = d.issues.map(lambda s: sum(a > 0 for a in s))
    assert len(d) == checks.length.sum() == 30942
    assert len(d[~d.forced])*4 == checks.calls.sum()
    assert np.isclose(d.output.sum(), checks.output.sum())
    assert all(len(g) == 1719 and g.path.nunique() == 30 for g in sa.by_cell(d).values())
    return sa.by_cell(d)


def private_k2_contrasts(cells):
    """Exploratory paired comparisons. The original public tests remain unchanged."""
    rows = []
    for metric, sign in (("output", 1), ("loss_reduction", -1)):
        col = "output" if sign == 1 else "loss"
        for weight in ("rounds", "episodes"):
            def value(info, k, goal):
                d = cells["new", info, k, goal]
                if weight == "rounds":
                    return sign * sa.ratio(d, col)
                means = d.groupby("path")[col].mean().reindex(range(30))
                return sign * (sa.W @ means.to_numpy()) / 30

            def add(label, delta):
                rows.append(sa.ci(delta, metric=metric, weight=weight, contrast=label))

            k2 = {g: value("private", 2, g) for g in "SNT"}
            for g in "SNT":
                for k in (1, 4):
                    add(f"K2-K{k}|private|{g}", k2[g] - value("private", k, g))
                add(f"public-private|K2|{g}", value("public", 2, g) - k2[g])
            for a, b in ("TS", "NS", "TN"):
                add(f"{a}-{b}|private|K2", k2[a] - k2[b])
            add("span K4 - span K2 |private",
                value("private", 4, "T") - value("private", 4, "S") - (k2["T"] - k2["S"]))
            add("neutral K2 - team K1 |private", k2["N"] - value("private", 1, "T"))
    return pd.DataFrame(rows)


def evidence(cells):
    seed = sa.SEED["new"]
    fb = sa.replay(seed, lambda x, t: sa.gain(x) > 1e-9)
    stats = sa.outcomes(cells, {("new", "first_best"): fb})
    assert len(stats) == 18
    stats["valid_votes"] = [4 * int((~d.forced).sum()) for d in cells.values()]
    contrasts = sa.goal_sensitivity(cells)
    selected = ["T-S|public|K2", "T-S|public|K4", "span K4 - span K2 |public",
                "K2-K1|public|N", "T-N|public|K1", "neutral K2 - team K1 |public",
                "public-private|K4|N", "K4 overlap (both - info - goal)"]
    intervals = contrasts[contrasts.contrast.isin(selected)].copy()
    # story_analysis expresses declines in loss as positive improvements.
    intervals.loc[intervals.metric == "loss", "metric"] = "loss_reduction"
    k2 = cells["new", "public", 2, "N"]
    additional = []
    for name, rule in [("FI7", lambda x, t: t >= 6), ("FI8", lambda x, t: t >= 7),
                       ("central_count", lambda x, t: (x > 0).sum() >= 2)]:
        bench = sa.replay(seed, rule)
        diff = sa.ratio(k2, "output") - sa.ratio(bench, "output", "length")
        additional.append(sa.ci(diff, contrast="K2-N minus "+name, metric="output", weight="rounds"))
    for metric in ("early_loss", "miss_loss"):
        v = [sa.ratio(cells["new", "public", 2, g], metric) for g in "ST"]
        additional.append(sa.ci(v[1]-v[0], contrast="T-S|public|K2", metric=metric, weight="rounds"))
    sub = k2.loc[~k2.forced].copy()
    sub["state"] = sub.issues.map(lambda x: ",".join(map(str, sorted(x, reverse=True))))
    states = sub.groupby("state").agg(rounds=("met", "size"), meetings=("met", "sum"),
                                      needed=("needed", "sum"), loss=("loss", "sum")).reset_index()
    states["loss_share"] = states.loss / states.loss.sum()
    states = states.sort_values("loss", ascending=False)
    return {"cells": stats.drop(columns="batch"), "states": states,
            "contrasts": pd.concat([intervals, pd.DataFrame(additional), private_k2_contrasts(cells)],
                                   ignore_index=True)}


def structural():
    data = ei.get_votes(ei.CURRENT)
    ei.init(data)
    ones = np.ones(30)
    params = ei.params(ei.engine.estimate(ones))
    archive = pd.read_csv(ei.OUT / "current_estimates.csv", index_col=0)
    for name, val in params.items():
        np.testing.assert_allclose(val, archive.loc[name, "estimate"], atol=2e-6)
    cv = []
    for idx in np.array_split(np.random.default_rng(77).permutation(30), 5):
        test = np.isin(np.arange(30), idx).astype(float)
        for (scope, g), res in ei.engine.estimate(ones-test, test=test).items():
            if g == "N":
                cv.append(dict(scope=scope, **res, win=int(res["full_loss"] < res["self_loss"])))
    cv = pd.DataFrame(cv).groupby("scope")[["heldout", "full_loss", "self_loss", "win"]].sum()
    for model in ("full", "self"):
        cv[model] = cv[model+"_loss"] / cv.heldout
    return data, cv.reset_index()


def check_intervals(data):
    rng = np.random.default_rng(30002)
    draws = [np.bincount(rng.integers(30, size=30), minlength=30) for _ in range(400)]
    with ProcessPoolExecutor(max_workers=2, initializer=ei.init, initargs=(data,)) as pool:
        results = pd.DataFrame(pool.map(ei.replicate, draws, chunksize=4))
    source = pd.read_csv(ei.OUT / "current_estimates.csv", index_col=0)
    for q, name in [(0.025, "low"), (0.975, "high")]:
        keys = [c for c in results if c.startswith(("alpha|", "lambda|"))]
        np.testing.assert_allclose(results[keys].quantile(q), source.loc[keys, name], atol=2e-6)


def response(fit, k, neutral=False):
    mask = (fit.k == k)
    if neutral:
        mask &= fit.goal == "N"
    n = fit.path_counts[mask].sum(1)
    coef = fa.logit(fit.x[mask], fit.path_yes[mask].sum(1)/n, n, ridge=1e-4)
    p = fa.expit(fit.grid @ coef)
    p[:, fit.pr.tau == 0] = 0
    return dp.team_meet_prob(fit.pr, p, dp.Mech(K=k))


def pivotal(cells, fit):
    """Ex post pivotality given others' actual votes. No inference of ex ante knowledge."""
    rows = []
    pr = fit.pr
    for k in KS:
        q = response(fit, k)
        dpi, dw = dp.gains(pr, dp.evaluate(pr, q))
        for goal in "SNT":
            d = cells["new", "public", k, goal]
            sel = d[~d.forced & (d.tau <= pr.sp.tau_cap) & (d.issues.map(max) <= pr.sp.x_max)]
            ix = dp.state_index(pr, sel.issues.tolist(), sel.tau.to_numpy())
            yes = np.array(sel.votes.tolist(), dtype=int)
            piv = (yes.sum(1)[:, None] - yes == k-1)
            valid = (np.array(sel.issues.tolist()) == 0) & (sel.n_hit.to_numpy()[:, None] > 0)
            conflict = piv & valid & (dpi[:, ix].T < 0) & (dw[ix, None] > 0)
            a = pd.DataFrame({"path": sel.path, "n": conflict.sum(1), "yes": (conflict * yes).sum(1)})
            rows.append(sa.ci(sa.ratio(a, "yes", "n"), k=k, goal=goal, n=a.n.sum(),
                              yes=a.yes.sum(), paths=a.loc[a.n > 0, "path"].nunique()))
    return pd.DataFrame(rows)


def policies(fit):
    """Exploratory public-neutral replay under frozen responses, no K interpolation."""
    pr = fit.pr
    q = np.stack([response(fit, k, True) for k in KS])
    h = (pr.own > 0).sum(0)
    high = (h >= 2) | (pr.own.sum(0) >= 3)
    fb = dp.fb_need(pr).astype(float)
    candidates = dict(zip(["K1", "K2", "K4"], q))
    candidates.update(FI7=(pr.tau >= 6).astype(float), FI8=(pr.tau >= 7).astype(float),
                      switch_time=np.where(pr.tau >= 6, q[0], q[1]),
                      switch_state=np.where(high, q[0], q[2]),
                      central_count=((h >= 2) & (pr.tau > 0)).astype(float),
                      central_FB=fb)
    current = q[1]
    for _ in range(50):
        _, gain = dp.gains(pr, dp.evaluate(pr, current))
        new = np.where(gain > 0, q.max(0), q.min(0))
        if np.max(abs(new - current)) < 1e-10:
            break
        current = new
    else:
        raise RuntimeError("Policy iteration failed")
    candidates["adaptive_DP"] = current
    rows = []
    for label, p in candidates.items():
        value = dp.evaluate(pr, p).sum(0)
        occ = dp.occupancy(pr, p)
        y = (1-pr.sp.config.delta)*value[0]
        np.testing.assert_allclose(y, occ @ ((1-p)*pr.out.sum(0)), atol=1e-8)
        rows.append(dict(policy=label, output=y, meet_rate=occ @ p))
    df = pd.DataFrame(rows).set_index("policy")
    df["efficiency"] = df.output / df.loc["central_FB", "output"]
    df["minus_K2"] = df.output - df.loc["K2", "output"]
    assert df.loc["adaptive_DP", "efficiency"] <= 1+1e-8
    assert df.loc["adaptive_DP", "output"] >= df.loc[list(df.index[:3]), "output"].max()-1e-8
    return df.reset_index()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--bootstrap", action="store_true", help="Also check 400 paired parameter refits")
    args = ap.parse_args()
    cells = formal_rounds()
    tables = evidence(cells)
    data, tables["prediction"] = structural()
    fit = fa.Fit(fa.decisions()[0], 30)
    tables["pivotal"] = pivotal(cells, fit)
    tables["policies"] = policies(fit)
    if not args.verify:
        OUT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        path = OUT / (name+".csv")
        if args.verify:
            pd.testing.assert_frame_equal(df.reset_index(drop=True), pd.read_csv(path),
                                          check_dtype=False, atol=2e-6, rtol=2e-6)
        else:
            df.to_csv(path, index=False, float_format="%.8f", lineterminator="\n")
        print(name, len(df), flush=True)
    if args.bootstrap:
        check_intervals(data)
        print("400 paired parameter refits checked")


if __name__ == "__main__":
    main()
