"""Paired PC/PP information experiment. No network. Exclude all K2 cells.

Primary comparison: one policy per rule and information regime, shared by goals.
Historical replication: estimate each neutral policy within its own batch.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

from estimate_formal_alpha import ROOT, GOAL, K, dp, features, logit
import json
import numpy as np
import pandas as pd
from scipy.special import expit
import scipy.sparse as sparse
import yaml

from meeting_game.runner import specs_from_config
from check_formal_public import audit_episode

OUT = ROOT / "results/or4ai_information"
CURRENT = ("or4ai_formal_public", "or4ai_formal_private")
OLD = ("main_luna_en_v1",)
SCOPES = ("private", "public", "both")
GOALS = ("S", "N", "T")


def sources(names):
    for name in names:
        cfg = yaml.safe_load((ROOT / "configs" / f"{name}.yaml").read_text(encoding="utf8"))
        cfg["output_dir"] = ROOT / cfg["output_dir"]
        assert cfg["episodes"] == 30
        for spec in specs_from_config(cfg):
            if spec.rule != "K2":
                for episode in range(30):
                    yield spec, episode


def get_votes(names):
    data = []
    for s, e in sources(names):
        with s.episode_path(e).open(encoding="utf8") as f:
            for row in map(json.loads, f):
                if row["type"] != "call" or not row["action_valid"]:
                    continue
                xs = row["issues"].copy()
                own = xs.pop(row["member"])
                data.append([GOAL[s.prompt_version], s.info, K[s.rule], e, row["tau"],
                             own, *sorted(xs), int(row["action"] == "COORDINATE")])
    return pd.DataFrame(data, columns="goal info k path tau own x1 x2 x3 vote".split())


class ReducedSpace:
    """The focal voter and three exchangeable peers. Aggregate states by sorted peer counts."""

    def __init__(self):
        pr = dp.prepare(dp.space(15))
        x = pr.own.T.copy()
        x[:, 1:] = np.sort(x[:, 1:], axis=1)
        sorted_id = dp.state_index(pr, x, pr.tau)
        self.keep, self.inverse = np.unique(sorted_id, return_inverse=True)
        self.inverse = self.inverse.ravel()
        self.multiplicity = np.bincount(self.inverse)
        keep = self.keep
        mapper = sparse.csr_matrix((np.ones(len(x)), (np.arange(len(x)), self.inverse)),
                                   shape=(len(x), len(keep)))
        P = pr.p_prod[keep] @ mapper
        P.sort_indices()
        self.full = pr
        self.pr = SimpleNamespace(sp=pr.sp, p_prod=P)
        self.tau = pr.tau[keep]
        self.payoffs = np.vstack([pr.out[0, keep], pr.out[1:, keep].sum(0)])
        self.private_key = pr.own[0, keep] * pr.sp.n_tau + self.tau
        t = np.broadcast_to(self.tau, (4, len(keep)))
        self.grid = features(pr.own[:, keep], pr.oth_with[:, keep], pr.oth_total[:, keep], t)

    def values(self, q, private):
        v = dp.evaluate(self.pr, q, reward=self.payoffs)
        delta = self.pr.sp.config.delta
        gains = delta * (v[:, :1] - (self.pr.p_prod @ v.T).T) - self.payoffs
        if private:
            occ = dp.occupancy(self.pr, q)
            key = self.private_key
            den = np.bincount(key, occ)
            # Match batch 03's rare-state fallback across all labelled states.
            def conditional(z):
                num = np.bincount(key, z * occ)
                fallback = np.bincount(key, z*self.multiplicity) / np.bincount(key,self.multiplicity)
                return np.where(den > 1e-12, num/np.maximum(den, 1e-300), fallback)[key]
            gains = np.stack([conditional(z) for z in gains])
        return gains.T

    def predict(self, beta, k, private):
        # Private features contain only own issues, tau and their interaction.
        if private:
            z = self.grid[:, :, :9] @ beta[:9] + self.grid[:, :, 12] * beta[9]
        else:
            z = self.grid @ beta
        p = expit(z)
        q = 1 - np.prod(1-p, axis=0) if k == 1 else np.prod(p, axis=0)
        q[self.tau == 0] = 0.
        return self.values(q, private)


class Analysis:
    def __init__(self, frame, space):
        self.space = space
        self.groups = sorted(frame.goal.unique())
        # Collapse private observations before fitting: no hidden state enters either logit.
        d = frame.copy()
        d.loc[d["info"] == "private", ["x1", "x2", "x3"]] = 0
        group = d.groupby(["goal", "info", "k", "own", "x1", "x2", "x3", "tau"], sort=True)
        cells = group.size().reset_index()
        self.n = np.zeros((len(cells), 30))
        self.votes = np.zeros_like(self.n)
        ix = group.ngroup().to_numpy(), d.path.to_numpy()
        np.add.at(self.n, ix, 1)
        np.add.at(self.votes, ix, d.vote.to_numpy())
        self.k = cells.k.to_numpy()
        self.g = cells.goal.to_numpy()
        self.info = cells["info"].to_numpy()
        t = cells.tau.to_numpy()
        xs = cells[["own","x1","x2","x3"]].to_numpy()
        self.grid_ix = space.inverse[dp.state_index(space.full, xs, t)]
        self.x = features(xs[:,0], (xs[:,1:]>0).sum(1), xs[:,1:].sum(1), t)
        self.first = (t == 1)
        self.within = (t <= 15) & (xs.max(1) <= 6)
        self.cells = [(info, k, (self.info == info) & (self.k == k))
                      for info in SCOPES[:2] for k in (1, 4)]

    def gains(self, count, target, mode):
        gains = np.zeros((len(count), 2))
        for info, k, pool in self.cells:
            private = info == "private"
            use_features = [*range(9),12] if private else slice(None)
            for goal in self.groups if mode == "own" else (None,):
                mask = pool if goal is None else pool & (self.g == goal)
                beta = logit(self.x[mask][:, use_features], target[mask], count[mask], ridge=1e-4)
                table = self.space.predict(beta, k, private)
                gains[mask] = table[self.grid_ix[mask]]
        return gains

    def estimate(self, w, mode="shared", single=False, test=None, detailed=False):
        counts = self.n @ w
        yes = self.votes @ w
        if mode == "within":
            counts[~self.within] = 0
        y = yes / np.maximum(counts, 1)
        gains = self.gains(counts * (self.g == 'N') if mode == 'neutral' else counts, y, mode)
        result = {}
        scopes = list(SCOPES)
        if single:
            scopes += [f"{i}_{k}" for i,k,_ in self.cells]
        for scope in scopes:
            selectors = [mask for i,k,mask in self.cells if scope in ("both",i,f"{i}_{k}")]
            X = np.column_stack([*selectors, self.first, gains])
            for g in (["N"] if mode == "neutral" else self.groups):
                region = (self.g == g) & np.logical_or.reduce(selectors)
                sel = region & (counts > 0)
                x, n = X[sel], counts[sel]
                b = logit(x, y[sel], n)
                lam, peer = b[-2:]
                alpha = peer / lam if lam > 1e-6 else np.nan
                values = dict(alpha=alpha, **{"lambda":lam}, peer_coef=peer, votes=int(n.sum()))
                if detailed:
                    u,v = x[:,-2:].T
                    cov = np.cov(u,v,fweights=n.astype(int))
                    prob = expit(x@b)
                    hess = x.T @ ((prob*(1-prob)*n)[:,None]*x)
                    values.update(corr=cov[0,1]/np.sqrt(cov[0,0]*cov[1,1]),
                                  condition=np.linalg.cond(hess), outside=int(not 0<alpha<1),
                                  conflict=int(n[u*v<0].sum()), clipped=int(n[~self.within[sel]].sum()))
                if test is not None:
                    nt = self.n[region] @ test
                    yt = self.votes[region] @ test
                    for name, columns in [("full",slice(None)),("self",slice(None,-1))]:
                        coef = b if name == "full" else logit(x[:,columns], y[sel], n)
                        z = X[region][:,columns] @ coef
                        values[name+"_loss"] = nt @ np.logaddexp(0,z) - yt @ z
                    values["heldout"] = int(nt.sum())
                result[scope,g] = values
        return result


def params(estimate):
    out = {}
    for metric in ["alpha","lambda","peer_coef"]:
        for (scope, goal), rec in estimate.items():
            out[metric,scope,goal] = rec[metric]
        for scope in SCOPES:
            def diff(a,b):
                return out[metric,scope,a] - out[metric,scope,b]
            if (scope,"S") in estimate:
                out[metric,scope,"N-S"] = diff("N","S")
                out[metric,scope,"T-N"] = diff("T","N")
        for goal in ["S","N","T","N-S","T-N"]:
            if (metric,"public",goal) in out:
                out[metric,"public-private",goal] = (out[metric,"public",goal] -
                                                     out[metric,"private",goal])
    return {"|".join(k):v for k,v in out.items()}


def init(frame):
    global engine
    engine = Analysis(frame, ReducedSpace())


def replicate(w):
    result = params(engine.estimate(w))
    # Also refit the neutral-only alternative for the cross-batch replication.
    if len(engine.groups)>1:
        result.update({"neutral|"+k:v for k,v in params(engine.estimate(w,"neutral")).items()})
    return result


def run_structural(history=False, reps=400, workers=2):
    OUT.mkdir(parents=True, exist_ok=True)
    tag = "batch03" if history else "current"
    data = get_votes(OLD if history else CURRENT)
    init(data)
    w = np.ones(30)
    recs = []
    for mode in (["shared"] if history else ["shared","own","within"]):
        fit = engine.estimate(w, mode, single=True, detailed=True)
        for (scope,g), values in fit.items():
            recs.append(dict(mode=mode, scope=scope, goal=g, **values))
    models=pd.DataFrame(recs)
    models.to_csv(OUT/f"{tag}_models.csv", index=False)
    print(models[models["mode"]=="shared"].to_string(index=False),flush=True)
    if not history:
        folds = []
        for fold, idx in enumerate(np.array_split(np.random.default_rng(77).permutation(30),5)):
            test=np.isin(np.arange(30),idx).astype(float)
            est=engine.estimate(w-test,test=test)
            for (scope,g), values in est.items():
                folds.append(dict(fold=fold, scope=scope, goal=g, **values))
        pd.DataFrame(folds).to_csv(OUT/"heldout.csv", index=False)
    if not reps:
        return
    point=replicate(w)
    rng=np.random.default_rng(30002 if not history else 10002)
    weights=[np.bincount(rng.integers(30,size=30),minlength=30) for _ in range(reps)]
    rows=[]
    with ProcessPoolExecutor(max_workers=workers, initializer=init,initargs=(data,)) as pool:
        for i, result in enumerate(pool.map(replicate,weights,chunksize=4),1):
            rows.append(result)
            if i%50==0:
                print(i,"/",reps,flush=True)
    draws=pd.DataFrame(rows)
    draws.to_csv(OUT/f"{tag}_draws.csv",index=False)
    ci=pd.DataFrame({"estimate":point,"low":draws.quantile(.025),"high":draws.quantile(.975),
                     "valid":draws.count()})
    ci.index.name="parameter"
    ci.to_csv(OUT/f"{tag}_estimates.csv")
    if not history:
        old=pd.read_csv(OUT/"batch03_estimates.csv",index_col=0)
        old_draw=pd.read_csv(OUT/"batch03_draws.csv")
        if len(old_draw)!=reps:
            raise ValueError("Use the same number of independent draws in the two batches")
        diff=[]
        for col in old_draw.columns:
            if 'public-private' in col:
                continue
            new="neutral|"+col
            delta=draws[new]-old_draw[col]
            diff.append(dict(parameter=col, old=old.loc[col,"estimate"], current=point[new],
                             change=point[new]-old.loc[col,"estimate"], low=delta.quantile(.025),
                             high=delta.quantile(.975), valid=delta.count()))
        print(pd.DataFrame(diff))
        pd.DataFrame(diff).to_csv(OUT/"neutral_replication.csv",index=False)


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--historical",action="store_true")
    ap.add_argument("--reps",type=int,default=400)
    ap.add_argument("--workers",type=int,default=2)
    args=ap.parse_args()
    run_structural(args.historical,args.reps,args.workers)
