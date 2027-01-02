"""PC/PP-only quality checks, performance and paired 3 x 2 x 2 comparisons. Offline."""
import argparse
import json
from pathlib import Path

from estimate_information import OUT, CURRENT, GOALS, get_votes, sources, audit_episode, ROOT
import numpy as np
import pandas as pd
from meeting_game.counterfactual import first_best_reference


def audit(all_data):
    sessions = list(sources(CURRENT if all_data else CURRENT[1:]))
    fb = first_best_reference(sessions[0][0].env.config("PC"), 6) if all_data else None
    rows = []
    ids, response_ids = set(), set()
    for spec, e in sessions:
        path = spec.episode_path(e)
        if not path.exists() and not all_data:
            continue
        row = audit_episode(spec, e, fb)
        row["info"] = spec.info
        if spec.base_seed != 30000 or e not in range(30):
            raise ValueError(path)
        with path.open(encoding="utf8") as f:
            for call in map(json.loads, f):
                if call["type"] == "call":
                    if call["call_id"] in ids or call["response_id"] in response_ids:
                        raise ValueError("Duplicate call or response")
                    ids.add(call["call_id"])
                    response_ids.add(call["response_id"])
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return
    sums = ["length", "calls", "invalid", "parse_fail", "retries", "model_mismatch"]
    print("Audited",len(rows),"episodes")
    print(df.groupby("info")[sums].sum().to_string(),flush=True)
    if all_data:
        if len(df)!=360 or df.groupby(["info","k","goal"]).size().ne(30).any():
            raise ValueError("Incomplete study")
        if not df.groupby("episode").length.nunique().eq(1).all():
            raise ValueError("Unpaired episode lengths")
        if df.model_mismatch.sum() or df.invalid.sum():
            raise ValueError("Check returned models or fallback actions before analysis")
        for spec in [sessions[0][0],sessions[-1][0]]:
            ledger = ROOT / ".cache" / "usage" / (spec.run_id + ".jsonl")
            if ledger.exists():
                with ledger.open(encoding="utf8") as f:
                    log = [r for r in map(json.loads,f) if "/K2-" not in r["call_id"]]
                print(spec.run_id,"PC/PP",len(log),sum(r["usd"] for r in log))
                if {v for v in ids if v.startswith(spec.run_id + "/")} != {c["call_id"] for c in log}:
                    raise ValueError("Meter and log mismatch")
        df.to_csv(OUT/"episodes.csv",index=False)
    return df


def contrasts(v):
    diffs = {}
    for k in (1, 4):
        # Two changes relative to the same private neutral baseline.
        diffs["public-private",str(k),"publicN-privateT"] = v["public",k,"N"] - v["private",k,"T"]
    for i in ("private","public"):
        for g in GOALS:
            diffs[i,"PC-PP",g] = v[i,1,g] - v[i,4,g]
        for k in (1,4):
            for a,b in [("N","S"),("T","N")]:
                diffs[i,str(k),f"{a}-{b}"] = v[i,k,a] - v[i,k,b]
    for k in ("1","4","PC-PP"):
        for g in (GOALS if k=="PC-PP" else (*GOALS, "N-S","T-N")):
            if k!="PC-PP" and g in GOALS:
                delta = v["public",int(k),g] - v["private",int(k),g]
            else:
                delta = diffs["public",k,g] - diffs["private",k,g]
            diffs["public-private",k,g] = delta
    return diffs


def describe(df):
    df=df.copy()
    visits=get_votes(CURRENT)
    visits["clear_peer"]=(visits.own==0)&(visits.x3>0)
    visits["clear_self"]=visits.own==0
    visits["clear_team"]=visits["clear_self"]&(visits.x3==0)
    keys=["info","k","goal"]
    for var in ("clear_peer","clear_self","clear_team"):
        v=visits[visits[var]].groupby([*keys,"path"]).vote.agg(["sum","size"])
        totals=df.set_index(keys+["episode"]).index
        stats=v.reindex(totals,fill_value=0)
        df[var+"_yes"]=stats["sum"].to_numpy()
        df[var+"_n"]=stats["size"].to_numpy()
    df["disagree"]=df.votes_1+df.votes_2+df.votes_3
    df["eligible"]=df.calls/4
    df["valid"]=df.calls-df.invalid
    metrics = {"output":("output","length"), "meet":("meetings","length"),
               "yes":("yes","valid"), "early":("early","meetings"), "miss":("miss","needed"),
               "disagree":("disagree","eligible"), "all_no":("votes_0","eligible"),
               "all_yes":("votes_4","eligible"),
               **{col:(col+"_yes",col+"_n") for col in ("clear_peer","clear_self","clear_team")}}
    grouped={key:g.sort_values("episode") for key,g in df.groupby(keys)}
    boots=np.random.default_rng(30001).integers(0,30,(10000,30))
    weights=np.stack([np.bincount(ix,minlength=30) for ix in boots]).astype(float)
    weights=np.vstack([np.ones(30), weights])
    summary=df.drop(columns="episode").groupby(keys).sum()
    estimates=[]
    for name,(num,den) in metrics.items():
        values={}
        for key,g in grouped.items():
            d=weights @ g[den].to_numpy()
            y=weights @ g[num].to_numpy()
            values[key]=np.divide(y,d,out=np.full_like(y,np.nan),where=d>0)
            summary.loc[key,name+"_rate"]=values[key][0]
        for (i,k,g),x in contrasts(values).items():
            ok=x[1:][np.isfinite(x[1:])]
            ci=np.quantile(ok,[.025,.975]) if len(ok) else (np.nan,np.nan)
            estimates.append(dict(metric=name, info=i, rule=k, goal=g, estimate=x[0],
                                  low=ci[0],high=ci[1],valid=len(ok)))
    summary.to_csv(OUT/"cells.csv")
    summary.loc["private"].to_csv(OUT/"private_cells.csv")
    pd.DataFrame(estimates).to_csv(OUT/"behavior_contrasts.csv",index=False)
    print(summary[[c+"_rate" for c in metrics]].round(4).to_string())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only",action="store_true")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    data=audit(not args.check_only)
    if not args.check_only:
        describe(data)
