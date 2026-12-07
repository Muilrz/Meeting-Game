"""Task 2 (independent re-analysis): structural estimation of alpha and lambda.

Model (HANDOFF §3.2): U_i(a) = (1-alpha) pi_i(a) + alpha W(a);
Pr(C) = sigmoid(b0 + b_pi * dpi + b_W * dW), lambda = b_pi + b_W, alpha = b_W / lambda.

The gains dpi, dW include continuation values. Four continuation assumptions:
  FB      future play is the first best (researcher's normative benchmark)
  EQ      future play is the rule's rational equilibrium
  BEH     future play is the LLM team's *own* observed behaviour in that cell
          (two-step CCP estimator, Hotz-Miller style; main specification)
  BEHinfo BEH, and in private cells the gains are averaged over the other
          members' issues given what the member sees (own issues, tau)

Run from the repo root:  uv run python claude_analysis/task2_structural.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy.optimize import minimize
from scipy.special import expit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import behavior_dp as B  # noqa: E402
import qre  # noqa: E402
from common import CELLS, decisions, out_dir, rounds_table, save_json  # noqa: E402
from sklearn_free import auc, brier, log_loss  # noqa: E402
from textcode import code  # noqa: E402

OUT = out_dir("task2")
RNG = np.random.default_rng(7)
TAU_CAP = 15
TAU_BINS = [0, 1, 2, 4, 7, 11, 1000]
TAU_LABELS = ["1", "2", "3-4", "5-7", "8-11", "12+"]


# ----- first stage: conditional choice probabilities ---------------------------------------


def tau_bin(tau) -> np.ndarray:
    """Label of the tau bin; tau = 0 (votes irrelevant) shares the '1' label."""
    t = np.maximum(np.asarray(tau), 1)
    return np.array(TAU_LABELS, dtype=object)[np.searchsorted(TAU_BINS, t, side="left") - 1]


def ccp_features(own, oth_with, oth_total, tau) -> pd.DataFrame:
    return pd.DataFrame({
        "own_b": np.minimum(own, 3).astype(int).astype(str),
        "oth_b": np.minimum(oth_with, 3).astype(int).astype(str),
        "oth_tot": np.minimum(oth_total, 8),
        "own_any": (np.asarray(own) > 0).astype(int),
        "tau_b": tau_bin(tau),
        "tau_c": np.minimum(tau, 20) / 10,
        "oth1": (np.asarray(oth_with) == 1).astype(int),
        "oth2": (np.asarray(oth_with) == 2).astype(int),
        "oth3": (np.asarray(oth_with) >= 3).astype(int),
    })


CCP_FORMULA = {
    "private": "vote_c ~ C(own_b) + C(tau_b) + own_any:tau_c",
    "public": "vote_c ~ C(own_b) + C(tau_b) + own_any:tau_c + C(oth_b) + own_any:oth1 + own_any:oth2 + own_any:oth3 + oth_tot",
}


def fit_ccp(d: pd.DataFrame, cell: str):
    g = d[d.cell == cell]
    X = ccp_features(g.own.to_numpy(), g.others_with_issue.to_numpy(), g.others_total.to_numpy(), g.tau.to_numpy())
    X["vote_c"] = g.vote_c.to_numpy()
    info = cell.split("-")[1]
    # light ridge penalty: some states have no C votes at all (e.g. nobody has an
    # issue under public information), which would otherwise separate perfectly
    return _RegGLM(smf.glm(CCP_FORMULA[info], X, family=sm.families.Binomial()))


class _RegGLM:
    """Ridge-penalised formula GLM with a .predict(DataFrame) like statsmodels."""

    def __init__(self, glm_model, alpha: float = 1e-4):
        self.model = glm_model
        self.params = glm_model.fit_regularized(alpha=alpha, L1_wt=0.0, maxiter=500).params

    def predict(self, X: pd.DataFrame) -> pd.Series:
        import patsy

        di = self.model.data.model_spec
        exog = patsy.build_design_matrices([di], X, return_type="dataframe")[0]
        return pd.Series(expit(exog.to_numpy() @ np.asarray(self.params)), index=X.index)


def _clip_levels(X: pd.DataFrame, model) -> pd.DataFrame:
    """Map categories never seen in a cell's data to the nearest seen level
    (e.g. tau >= 12 in a cell whose longest gap was 11)."""
    order = {"own_b": ["0", "1", "2", "3"], "oth_b": ["0", "1", "2", "3"], "tau_b": TAU_LABELS}
    seen = model.model.data.frame
    for col, levels in order.items():
        if col not in seen:
            continue
        have = [l for l in levels if l in set(seen[col])]
        pos = {l: i for i, l in enumerate(levels)}
        hv = np.array([pos[l] for l in have])
        X[col] = [l if l in have else have[int(np.abs(hv - pos[l]).argmin())] for l in X[col]]
    return X


def ccp_on_space(model, pr: B.Prepared) -> np.ndarray:
    n, S = pr.own.shape
    p = np.empty((n, S))
    for i in range(n):
        X = ccp_features(pr.own[i], pr.oth_with[i], pr.oth_total[i], pr.tau)
        X = _clip_levels(X, model)
        p[i] = model.predict(X).to_numpy()
    p[:, pr.tau == 0] = 0.0
    return p


# ----- structural logit ---------------------------------------------------------------------


def to_alpha_lambda(b_pi, b_w, cov=None):
    lam = b_pi + b_w
    alpha = b_w / lam
    if cov is None:
        return alpha, lam, np.nan, np.nan
    # delta method: grad of alpha wrt (b_pi, b_w) = (-b_w, b_pi) / lam^2
    g = np.array([-b_w, b_pi]) / lam**2
    se_a = float(np.sqrt(g @ cov @ g))
    se_l = float(np.sqrt(np.ones(2) @ cov @ np.ones(2)))
    return alpha, lam, se_a, se_l


def structural_fit(g: pd.DataFrame, ref: str, extra: list[str] | None = None, intercepts: str | None = None):
    X = pd.DataFrame({"dpi": g[f"dpi_{ref}"], "dW": g[f"dW_{ref}"]})
    if intercepts == "cell":
        for c in CELLS[1:]:
            X[c] = (g.cell == c).astype(int)
    for e in extra or []:
        X[e] = g[e].astype(float)
    X = sm.add_constant(X, has_constant="add")
    mod = sm.GLM(g.vote_c, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": g.episode})
    cov = mod.cov_params().loc[["dpi", "dW"], ["dpi", "dW"]].to_numpy()
    a, l, sa, sl = to_alpha_lambda(mod.params["dpi"], mod.params["dW"], cov)
    return mod, {"alpha": a, "alpha_se": sa, "lambda": l, "lambda_se": sl, "b_pi": mod.params["dpi"],
                 "b_W": mod.params["dW"], "b0": mod.params["const"], "loglik": mod.llf, "n": int(mod.nobs),
                 "aic": mod.aic, "corr_dpi_dW": float(np.corrcoef(X.dpi, X.dW)[0, 1])}


def constrained_fit(g: pd.DataFrame, ref: str):
    """alpha in [0,1], lambda > 0 via alpha = sigmoid(a), lambda = exp(l)."""
    y = g.vote_c.to_numpy()
    dpi, dw = g[f"dpi_{ref}"].to_numpy(), g[f"dW_{ref}"].to_numpy()

    def nll(th):
        b0, a, l = th
        al, lam = expit(a), np.exp(l)
        z = b0 + lam * ((1 - al) * dpi + al * dw)
        return -(y * z - np.logaddexp(0, z)).sum()

    r = minimize(nll, np.array([-2.0, 0.0, 0.0]), method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-7, "fatol": 1e-7})
    return {"alpha": float(expit(r.x[1])), "lambda": float(np.exp(r.x[2])), "b0": float(r.x[0]), "loglik": -float(r.fun)}


def seed_bootstrap(g: pd.DataFrame, ref: str, reps: int = 400, extra=None, intercepts=None) -> dict:
    seeds = g.episode.unique()
    by_seed = {s: g[g.episode == s] for s in seeds}
    al, la = [], []
    for _ in range(reps):
        pick = RNG.choice(seeds, len(seeds))
        gb = pd.concat([by_seed[s].assign(episode=k) for k, s in enumerate(pick)])
        X = pd.DataFrame({"dpi": gb[f"dpi_{ref}"], "dW": gb[f"dW_{ref}"]})
        if intercepts == "cell":
            for c in CELLS[1:]:
                X[c] = (gb.cell == c).astype(int)
        for e in extra or []:
            X[e] = gb[e].astype(float)
        X = sm.add_constant(X, has_constant="add")
        try:
            m = sm.GLM(gb.vote_c, X, family=sm.families.Binomial()).fit()
            a, l, _, _ = to_alpha_lambda(m.params["dpi"], m.params["dW"])
            al.append(a)
            la.append(l)
        except Exception:  # noqa: BLE001
            continue
    al, la = np.array(al), np.array(la)
    return {"alpha_ci": np.percentile(al, [2.5, 97.5]).tolist(), "lambda_ci": np.percentile(la, [2.5, 97.5]).tolist(),
            "alpha_boot_median": float(np.median(al)), "reps": int(len(al))}


# ----- finite mixture (latent classes) over member-episodes ----------------------------------


def mixture(g: pd.DataFrame, ref: str, K: int, iters: int = 300, seed: int = 0):
    """EM for a K-class mixture of structural logits; units = member-episodes.
    Each class has its own (b0, b_pi, b_W) and cell intercept shifts."""
    rng = np.random.default_rng(seed)
    unit = (g.cell + "|" + g.episode.astype(str) + "|" + g.member.astype(str)).to_numpy()
    uid, uinv = np.unique(unit, return_inverse=True)
    X = np.column_stack([np.ones(len(g))] + [(g.cell == c).astype(float).to_numpy() for c in CELLS[1:]]
                        + [g[f"dpi_{ref}"].to_numpy(), g[f"dW_{ref}"].to_numpy()])
    y = g.vote_c.to_numpy().astype(float)
    U = len(uid)
    resp = rng.dirichlet(np.ones(K), size=U)
    betas = np.zeros((K, X.shape[1]))
    prev = -np.inf
    for it in range(iters):
        # M-step: weighted logits
        for k in range(K):
            w = resp[uinv, k]
            m = sm.GLM(y, X, family=sm.families.Binomial(), freq_weights=w + 1e-10).fit(start_params=betas[k] if it else None)
            betas[k] = m.params
        pi = resp.mean(0)
        # E-step
        ll_k = np.zeros((U, K))
        for k in range(K):
            z = X @ betas[k]
            li = y * z - np.logaddexp(0, z)
            ll_k[:, k] = np.bincount(uinv, weights=li, minlength=U)
        a = ll_k + np.log(pi)[None, :]
        mx = a.max(1, keepdims=True)
        tot = mx[:, 0] + np.log(np.exp(a - mx).sum(1))
        resp = np.exp(a - tot[:, None])
        ll = tot.sum()
        if abs(ll - prev) < 1e-6:
            break
        prev = ll
    npar = K * X.shape[1] + (K - 1)
    classes = []
    for k in range(K):
        b_pi, b_w = betas[k][-2], betas[k][-1]
        alpha, lam, _, _ = to_alpha_lambda(b_pi, b_w)
        classes.append({"share": float(pi[k]), "alpha": float(alpha), "lambda": float(lam), "b0_PC_private": float(betas[k][0]),
                        "cell_shifts": dict(zip(CELLS[1:], betas[k][1:4].round(3).tolist())),
                        "b_pi": float(b_pi), "b_W": float(b_w)})
    unit_cells = pd.Series(uid).str.split("|").str[0].to_numpy()
    return {"K": K, "loglik": float(ll), "bic": float(-2 * ll + npar * np.log(len(y))), "aic": float(-2 * ll + 2 * npar),
            "classes": classes, "iterations": it + 1,
            "class_by_cell": pd.DataFrame(resp, index=unit_cells).groupby(level=0).mean().round(3).to_dict("index")}


# ----- main ----------------------------------------------------------------------------------


def main() -> None:
    d = decisions()
    d = pd.concat([d, code(d.rationale)[["misread_unavailable"]]], axis=1)
    d["tau1"] = (d.tau == 1).astype(int)
    report: dict = {"n_decisions": len(d)}

    # first stage and behavioural continuation values
    pr = B.prepare(B.space(TAU_CAP))
    idx = B.state_index(pr, np.array(d.issues.tolist()), d.tau.to_numpy())
    d["dpi_BEH"], d["dW_BEH"] = np.nan, np.nan
    d["dpi_BEHinfo"], d["dW_BEHinfo"] = np.nan, np.nan
    d["ccp"] = np.nan
    ccp_store, fit_rows = {}, []
    rt = rounds_table()
    for cell in CELLS:
        mod = fit_ccp(d, cell)
        p = ccp_on_space(mod, pr)
        mech = B.Mech(K=1 if cell.startswith("PC") else 4, info=cell.split("-")[1])
        q = B.team_meet_prob(pr, p, mech)
        V = B.evaluate(pr, q)
        dpi, dw = B.gains(pr, V)
        sel = (d.cell == cell).to_numpy()
        m = d.member.to_numpy()[sel]
        si = idx[sel]
        d.loc[sel, "dpi_BEH"] = dpi[m, si]
        d.loc[sel, "dW_BEH"] = dw[si]
        d.loc[sel, "ccp"] = p[m, si]
        if mech.info == "private":
            occ = B.occupancy(pr, q)
            dpi_i = B.private_average(pr, dpi, occ)
            dw_i = B.private_average(pr, np.broadcast_to(dw, dpi.shape).copy(), occ)
            d.loc[sel, "dpi_BEHinfo"] = dpi_i[m, si]
            d.loc[sel, "dW_BEHinfo"] = dw_i[m, si]
        else:
            d.loc[sel, "dpi_BEHinfo"] = dpi[m, si]
            d.loc[sel, "dW_BEHinfo"] = dw[si]
        ccp_store[cell] = (p, q, mech)
        # model-implied stationary metrics vs observed (checks the first stage + independence)
        sm_ = B.summarize_policy(pr, q, p, mech, B.fb_need(pr), None)
        o = rt[rt.cell == cell]
        el = o[o.eligible]
        fit_rows.append({"cell": cell, "source": "CCP (independent votes)", **{k: sm_[k] for k in
                         ["welfare_per_round", "team_coord_rate", "individual_coord_rate", "missed_coord_rate", "mean_backlog"]}})
        fit_rows.append({"cell": cell, "source": "observed", "welfare_per_round": o.welfare.mean(), "team_coord_rate": o.outcome_c.mean(),
                         "individual_coord_rate": el.n_votes_c.sum() / el.n_members.sum(),
                         "missed_coord_rate": 1 - el[el.need].outcome_c.mean(), "mean_backlog": o.total_issues.mean()})
    pd.DataFrame(fit_rows).to_csv(OUT / "first_stage_implied_vs_observed.csv", index=False)
    report["first_stage_implied_vs_observed"] = pd.DataFrame(fit_rows).round(4).to_dict("records")

    # within-round vote dependence: observed vs independent-vote prediction (eligible rounds)
    dep = []
    for cell in CELLS:
        g = d[d.cell == cell]
        grp = g.groupby(["episode", "period"])
        obs_k = grp.vote_c.sum()
        # Poisson-binomial predicted distribution from the CCP
        pred = np.zeros(5)
        for _, gg in grp:
            dist = np.zeros(5)
            dist[0] = 1
            for pv in gg.ccp:
                new = dist * (1 - pv)
                new[1:] += dist[:-1] * pv
                dist = new
            pred += dist
        obs = np.bincount(obs_k, minlength=5)[:5]
        dep.append({"cell": cell, **{f"obs_{k}C": int(obs[k]) for k in range(5)}, **{f"pred_{k}C": float(pred[k]) for k in range(5)}})
    pd.DataFrame(dep).to_csv(OUT / "vote_count_distribution_vs_independence.csv", index=False)
    report["vote_count_distribution_vs_independence"] = dep

    d.to_pickle(OUT / "decisions_with_gains.pkl")

    # structural estimates
    refs = ["FB", "EQ", "BEH", "BEHinfo"]
    rows = []
    for ref in refs:
        for scope in ["pooled", "pooled_cell_intercepts"] + CELLS + ["PC", "PP", "private", "public"]:
            if scope == "pooled":
                g, inter = d, None
            elif scope == "pooled_cell_intercepts":
                g, inter = d, "cell"
            elif scope in CELLS:
                g, inter = d[d.cell == scope], None
            elif scope in ("PC", "PP"):
                g, inter = d[d.rule == scope], None
            else:
                g, inter = d[d["info"] == scope], None
            for spec, extra, sub in [("base", None, g), ("tau1_dummy", ["tau1"], g),
                                     ("drop_misread_tau1", None, g[(g.tau >= 2) & ~g.misread_unavailable])]:
                _, r = structural_fit(sub, ref, extra, inter)
                rows.append({"reference": ref, "scope": scope, "spec": spec, **r})
    est = pd.DataFrame(rows)
    est.to_csv(OUT / "structural_estimates.csv", index=False)

    # main specification: BEHinfo, cell intercepts, tau1 dummy
    main_mod, main_r = structural_fit(d, "BEHinfo", ["tau1"], "cell")
    main_r["bootstrap"] = seed_bootstrap(d, "BEHinfo", 400, ["tau1"], "cell")
    main_r["params"] = main_mod.params.to_dict()
    main_r["cluster_se"] = main_mod.bse.to_dict()
    report["main_spec"] = main_r
    # per cell with bootstrap CIs (BEHinfo, tau1 dummy)
    cell_main = {}
    for cell in CELLS:
        g = d[d.cell == cell]
        _, r = structural_fit(g, "BEHinfo", ["tau1"])
        r["bootstrap"] = seed_bootstrap(g, "BEHinfo", 300, ["tau1"])
        r["constrained"] = constrained_fit(g[g.tau >= 2], "BEHinfo")
        cell_main[cell] = r
    report["by_cell_main"] = cell_main
    for ref in refs:
        report.setdefault("constrained_pooled", {})[ref] = constrained_fit(d[d.tau >= 2], ref)

    # pivotal-voting alternative: weight gains by the chance of being pivotal
    piv = np.empty(len(d))
    for cell in CELLS:
        p, q, mech = ccp_store[cell]
        sel = (d.cell == cell).to_numpy()
        m = d.member.to_numpy()[sel]
        si = idx[sel]
        others = np.stack([p[j, si] for j in range(4)], 1)  # (N, 4)
        mask = np.ones_like(others, dtype=bool)
        mask[np.arange(len(m)), m] = False
        o = others[mask].reshape(len(m), 3)
        piv[sel] = np.prod(1 - o, 1) if mech.K == 1 else np.prod(o, 1)
    d["piv"] = piv
    d["dpi_PIV"] = d.piv * d.dpi_BEHinfo
    d["dW_PIV"] = d.piv * d.dW_BEHinfo
    comp = []
    for scope in ["pooled"] + CELLS:
        g = d if scope == "pooled" else d[d.cell == scope]
        inter = "cell" if scope == "pooled" else None
        for ref in ["BEHinfo", "PIV"]:
            _, r = structural_fit(g, ref, ["tau1"], inter)
            comp.append({"scope": scope, "model": "sincere" if ref == "BEHinfo" else "pivotal", **r})
    pd.DataFrame(comp).to_csv(OUT / "sincere_vs_pivotal.csv", index=False)
    report["sincere_vs_pivotal"] = pd.DataFrame(comp)[["scope", "model", "alpha", "lambda", "loglik", "aic"]].round(4).to_dict("records")
    report["pivot_prob_mean_by_cell"] = d.groupby("cell").piv.mean().round(4).to_dict()

    # out-of-sample fit by seed folds
    folds = np.array_split(RNG.permutation(30), 5)
    cv = []
    for name, maker in {
        "null (cell intercepts)": lambda tr: ("vote_c ~ C(cell)", None),
        "structural FB": lambda tr: ("FB", "s"),
        "structural EQ": lambda tr: ("EQ", "s"),
        "structural BEH": lambda tr: ("BEH", "s"),
        "structural BEHinfo": lambda tr: ("BEHinfo", "s"),
        "reduced form (CCP covariates)": lambda tr: ("rf", None),
    }.items():
        ys, ps = [], []
        for f in folds:
            te = d.episode.isin(f)
            tr, tst = d[~te], d[te]
            spec, kind = maker(tr)
            if kind == "s":
                X = lambda g: sm.add_constant(pd.concat([g[[f"dpi_{spec}", f"dW_{spec}", "tau1"]],
                                                         pd.get_dummies(g.cell)[CELLS[1:]].astype(float)], axis=1), has_constant="add")
                m = sm.GLM(tr.vote_c, X(tr), family=sm.families.Binomial()).fit()
                pp = m.predict(X(tst))
            elif spec == "rf":
                pp = np.empty(len(tst))
                for cell in CELLS:
                    mm = fit_ccp(tr, cell)
                    s2 = (tst.cell == cell).to_numpy()
                    t2 = tst[s2]
                    pp[s2] = mm.predict(_clip_levels(ccp_features(t2.own.to_numpy(), t2.others_with_issue.to_numpy(),
                                                                  t2.others_total.to_numpy(), t2.tau.to_numpy()), mm))
            else:
                m = smf.glm(spec, tr, family=sm.families.Binomial()).fit()
                pp = m.predict(tst)
            ys.append(tst.vote_c.to_numpy())
            ps.append(np.asarray(pp))
        y, p_ = np.concatenate(ys), np.concatenate(ps)
        cv.append({"model": name, "log_loss": log_loss(y, p_), "brier": brier(y, p_), "auc": auc(y, p_)})
    pd.DataFrame(cv).to_csv(OUT / "out_of_sample_by_seed_folds.csv", index=False)
    report["out_of_sample"] = cv

    # latent classes
    mix = [mixture(d[d.tau >= 2], "BEHinfo", K) for K in (1, 2, 3, 4)]
    report["mixture"] = mix
    save_json(mix, OUT / "latent_class_mixture.json")

    # dynamic validation of the structural policy as a quantal-response fixed point
    val = []
    params = main_mod.params
    for cell in CELLS:
        b0 = params["const"] + (params[cell] if cell in params else 0.0)
        par = qre.Params(alpha=main_r["alpha"], lam=main_r["lambda"], b0=b0, b_tau1=params["tau1"])
        mech = ccp_store[cell][2]
        p, q, V, info = qre.solve(pr, mech, par, p0=ccp_store[cell][0])
        s_ = B.summarize_policy(pr, q, p, mech, B.fb_need(pr), None)
        val.append({"cell": cell, "source": "structural QRE (main spec)", **s_, **info})
    pd.DataFrame(val).to_csv(OUT / "qre_dynamic_validation.csv", index=False)
    report["qre_dynamic_validation"] = pd.DataFrame(val).round(4).to_dict("records")

    save_json(report, OUT / "task2_summary.json")
    figures(d, est)
    print("task2 done")


def figures(d: pd.DataFrame, est: pd.DataFrame) -> None:
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    e = est[(est.spec == "tau1_dummy") & est.scope.isin(CELLS + ["pooled_cell_intercepts"])]
    for k, ref in enumerate(["FB", "EQ", "BEH", "BEHinfo"]):
        g = e[e.reference == ref].set_index("scope").loc[CELLS + ["pooled_cell_intercepts"]]
        x = np.arange(len(g)) + (k - 1.5) * 0.18
        ax[0].errorbar(x, g.alpha, yerr=1.96 * g.alpha_se, fmt="o", ms=4, capsize=2, label=ref)
        ax[1].errorbar(x, g["lambda"], yerr=1.96 * g.lambda_se, fmt="o", ms=4, capsize=2, label=ref)
    for a, t in zip(ax, ["alpha (weight on team welfare)", "lambda (choice sensitivity)"]):
        a.set_xticks(range(5), ["PC-priv", "PC-pub", "PP-priv", "PP-pub", "pooled"], rotation=30)
        a.set_title(t)
        a.axhline(0, color="grey", lw=0.6)
    ax[0].axhline(1, color="grey", lw=0.6, ls="--")
    ax[0].set_ylim(-0.6, 1.6)
    ax[0].legend(frameon=False, fontsize=7, title="continuation", title_fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig1_alpha_lambda_by_reference.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(1, 4, figsize=(12, 3), sharey=True)
    for a, cell in zip(ax, CELLS):
        g = d[d.cell == cell].copy()
        g["u"] = g.dW_BEHinfo
        g["bin"] = pd.qcut(g.u, 12, duplicates="drop")
        t = g.groupby("bin", observed=True).agg(x=("u", "mean"), y=("vote_c", "mean"), pc=("ccp", "mean"))
        a.plot(t.x, t.y, "o", label="observed")
        a.plot(t.x, t.pc, "-", label="first-stage CCP")
        a.set_title(cell)
        a.set_xlabel("team gain dW (own-behaviour continuation)")
    ax[0].set_ylabel("P(COORDINATE)")
    ax[0].legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "fig2_vote_vs_team_gain.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
