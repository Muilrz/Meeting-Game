"""Compare neutral votes across independent batches. Offline diagnostic only."""
from estimate_information import CURRENT, OLD, OUT, get_votes, sources, audit_episode
import numpy as np
import pandas as pd


def main():
    # Verify that archived prompts, rules, paths, and model names still match.
    old = [audit_episode(s, e) for s, e in sources(OLD)]
    assert not any(r["invalid"] or r["model_mismatch"] for r in old)
    x = get_votes(OLD)
    y = get_votes(CURRENT)
    y = y[y.goal == "N"]
    rng = np.random.default_rng(10300)
    weights = rng.multinomial(30, np.ones(30)/30, size=(2, 10000))
    rows=[]
    for (info,k), group in x.groupby(["info","k"]):
        other=y[(y["info"]==info)&(y.k==k)]
        keys=["own","tau"] + ([] if info=="private" else ["x1","x2","x3"])
        for own in ["all","zero","positive"]:
            rec=dict(info=info,k=k,own=own)
            sims=[]
            support=[]
            for j,(tag,data) in enumerate([("old",group),("new",other)]):
                if own!="all":
                    data=data[(data.own==0)==(own=="zero")]
                by=data.groupby("path").vote.agg(["sum","size"]).reindex(range(30),fill_value=0)
                den=weights[j]@by["size"].to_numpy()
                num=weights[j]@by["sum"].to_numpy()
                sims.append(np.divide(num,den,out=np.full_like(num,np.nan,dtype=float),where=den>0))
                rec[tag+"_n"]=len(data)
                rec[tag+"_yes"]=data.vote.mean()
                support.append(data.groupby(keys).vote.agg(["sum","size"]))
            pair=support[0].add_suffix("_old").join(support[1].add_suffix("_new"),how="inner")
            w=pair[["size_old","size_new"]].min(axis=1)
            rec["overlap_n"]=w.sum()
            for tag in ["old","new"]:
                rec[tag+"_matched"]=np.average(pair["sum_"+tag]/pair["size_"+tag],weights=w)
            rec["delta"]=rec["new_yes"]-rec["old_yes"]
            rec["low"],rec["high"]=np.nanquantile(sims[1]-sims[0],[.025,.975])
            rows.append(rec)
    df=pd.DataFrame(rows)
    df.to_csv(OUT/"neutral_votes.csv",index=False)
    print(df.round(4).to_string(index=False))
    # Difference in the public-private parameter gap, paired within each batch.
    olds=pd.read_csv(OUT/"batch03_draws.csv")
    news=pd.read_csv(OUT/"current_draws.csv")
    a=pd.read_csv(OUT/"batch03_estimates.csv",index_col=0)
    b=pd.read_csv(OUT/"current_estimates.csv",index_col=0)
    gaps=[]
    for key in ("alpha","lambda"):
        name=key+"|public-private|N"
        before=a.loc[name,"estimate"]
        after=b.loc["neutral|"+name,"estimate"]
        diff=news["neutral|"+name]-olds[name]
        gaps.append(dict(parameter=key,old_gap=before,new_gap=after,change=after-before,
                         low=diff.quantile(.025),high=diff.quantile(.975),valid=diff.count()))
    pd.DataFrame(gaps).to_csv(OUT/"neutral_gap.csv",index=False)


if __name__=="__main__":
    main()
