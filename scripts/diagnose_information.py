"""Extra checks on matched support, prediction and ledger. Offline, after main analysis."""
import json
import numpy as np
import pandas as pd
from scipy.stats import binomtest

from estimate_information import OUT, CURRENT, ROOT, get_votes, sources


def support(votes):
    # Descriptive only: current state is itself a result of earlier policies.
    keys = ["goal","k","own","x1","x2","x3","tau"]
    counts = (votes.groupby(keys+["info"]).vote.agg(["size","sum"]).unstack("info").fillna(0))
    rows=[]
    for (g,k), tab in counts.groupby(level=["goal","k"]):
        x=tab.index.to_frame(index=False)
        for which,mask in [("all",np.ones(len(x),bool)),
                           ("no_own_with_peers",(x.own.eq(0)&x.x3.gt(0)).to_numpy())]:
            a=tab.iloc[mask]
            w=a["size"].min(axis=1)
            row=dict(goal=g,k=k,subset=which,overlap=int(w.sum()),states=int((w>0).sum()))
            for i in ("private","public"):
                row[i+"_support"]=w.sum()/a["size",i].sum()
                row[i+"_rate"]=(w*a["sum",i]/a["size",i].replace(0,np.nan)).sum()/w.sum()
            row["public_minus_private"]=row["public_rate"]-row["private_rate"]
            rows.append(row)
    pd.DataFrame(rows).to_csv(OUT/"state_overlap.csv",index=False)


def lengths():
    d=pd.read_csv(OUT/"episodes.csv")
    rows=[]
    for (g,k),group in d.groupby(["goal","k"]):
        x=group.pivot(index="episode",columns="info",values="output")
        l=group.groupby("episode").length.first()
        y=x.public-x.private
        loo=(y.sum()-y)/(l.sum()-l)
        keep=l<l.nlargest(2).min()
        wins=int((y>0).sum())
        losses=int((y<0).sum())
        rows.append(dict(goal=g,k=k,overall=y.sum()/l.sum(),equal_weight=(y/l).mean(),
                         no_longest_two=y[keep].sum()/l[keep].sum(),loo_low=loo.min(),loo_high=loo.max(),
                         wins=wins,losses=losses,ties=len(y)-wins-losses,
                         sign_p=binomtest(wins,wins+losses).pvalue if wins+losses else 1.))
    stats=pd.DataFrame(rows).sort_values("sign_p")
    stats["sign_holm"]=(stats.sign_p*np.arange(len(rows),0,-1)).cummax().clip(upper=1)
    stats.sort_values(["goal","k"]).to_csv(OUT/"path_sensitivity.csv",index=False)


def prediction():
    cv=pd.read_csv(OUT/"heldout.csv")
    df=cv.groupby(["scope","goal"])[["heldout","full_loss","self_loss"]].sum()
    df["nll_full"]=df.full_loss/df.heldout
    df["nll_self"]=df.self_loss/df.heldout
    df["improvement"]=df.nll_self-df.nll_full
    df["wins"]=cv.assign(win=cv.full_loss<cv.self_loss).groupby(["scope","goal"]).win.sum()
    df.to_csv(OUT/"prediction.csv")


def meter():
    cfg="or4ai_formal_private_v1"
    ledger=ROOT/".cache"/"usage"/(cfg+".jsonl")
    if not ledger.exists():
        return
    usage={};count=0
    with ledger.open(encoding="utf8") as stream:
        for item in map(json.loads,stream):
            usage[item["call_id"]]=item
            count+=1
    assert count==len(usage)
    ids=set()
    seen_calls=set()
    extra_attempts=0
    cached_calls=0
    for spec,e in sources(CURRENT[1:]):
        for row in map(json.loads,spec.episode_path(e).read_text(encoding="utf8").splitlines()):
            if row["type"]!="call":
                continue
            bill=usage[row["call_id"]]
            assert row["call_id"] not in seen_calls
            seen_calls.add(row["call_id"])
            extra_attempts+=row["attempts"]-1
            cached_calls+=int(row["from_cache"])
            assert row["response_id"] and row["response_id"] not in ids
            assert row["model"]==bill["model"]==spec.model
            assert row["input_tokens"]==bill["uncached"]+bill["cached"]
            assert row["output_tokens"]==bill["output"]
            ids.add(row["response_id"])
    assert count==len(ids) and seen_calls==set(usage)
    cost={name:sum(row[name] for row in usage.values()) for name in ("uncached","cached","output","usd")}
    print(count,cost)
    info=dict(unique_calls=count,extra_attempts=extra_attempts,cached_calls=cached_calls,**cost)
    (OUT/"usage_private.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf8")


def validate():
    cells=pd.read_csv(OUT/"cells.csv")
    np.testing.assert_allclose(cells.all_yes_rate + cells.all_no_rate + cells.disagree_rate,1.)
    assert (cells.loc[cells.k==4,"votes_4"]==cells.loc[cells.k==4,"meetings"]).all()
    np.testing.assert_allclose(cells.loc[cells.k==1,"eligible"]-cells.loc[cells.k==1,"votes_0"],
                               cells.loc[cells.k==1,"meetings"])
    prev=pd.read_csv(OUT.parent/"or4ai_formal_public_v1"/"alpha_intervals.csv",index_col=0)
    now=pd.read_csv(OUT/"current_estimates.csv",index_col=0)
    for g in ("N","S","T"):
        for m in ("alpha","lambda"):
            np.testing.assert_allclose(now.loc[m+"|public|"+g,"estimate"],
                                       prev.loc[m+"_"+g,"estimate"],atol=1e-6)
        for i in ("private","public"):
            n=cells.loc[(cells.goal==g)&(cells["info"]==i),"valid"].sum()
            cv=pd.read_csv(OUT/"prediction.csv")
            assert cv.loc[(cv.goal==g)&(cv.scope==i),"heldout"].item()==n
    print("Cell totals, held-out counts and prior public estimates verified.")


if __name__=="__main__":
    meter()
    support(get_votes(CURRENT))
    lengths()
    prediction()
    validate()
