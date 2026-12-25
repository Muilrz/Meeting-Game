"""Offline audit, matched diagnostics and direct weight estimates."""
from run_direct_v1 import (CFG,ROOT,DIR,RUN,BATCHES,order,questions,extract,np,pd,json)
from run_direct_boundary import RUN2, SEED, boundary
from run_direct_position import RUN3, SEED3, reordered
from preference_choices import score
from scipy.special import expit
from itertools import combinations


def audit(run,items,seed):
    rows=[]
    for b in BATCHES:
        path=ROOT/"data/raw"/run/f"batch{b}.jsonl"
        by_order=order(b,items,seed)
        data=[json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
        assert len(data)==len(items)==len(set(r["id"] for r in data))
        for r in data:
            k=r["id"]
            assert by_order[r["order"]]==k and r["batch"]==b
            assert r["call_id"]==f"{run}/{b}/{k}" and r["prompt"]==items[k]["prompt"]
            assert r["model"]==CFG["model"] and r["effort"]==CFG["effort"]
            assert extract(r["answer"])==r["choice"] and r["choice"] in ("A","B")
        rows.extend(data)
    raw=pd.DataFrame(rows)
    assert raw.call_id.is_unique and raw.response_digest.is_unique
    bill=ROOT/".cache"/"usage"/(run+".jsonl")
    if bill.exists():
        ledger=pd.read_json(bill,lines=True).set_index("call_id")
        assert len(ledger)==len(raw) and ledger.index.is_unique
        c=ledger.loc[raw.call_id]
        assert np.all((c.uncached+c.cached).values==raw.input_tokens.values)
        assert np.all(c.output.values==raw.output_tokens.values)
    p=CFG["price"]
    cost=((raw.input_tokens-raw.cached_tokens)*p["input"]+raw.cached_tokens*p["cached_input"]+
          raw.output_tokens*p["output"])/1e6
    if bill.exists():
        np.testing.assert_allclose(cost,c.usd.values)
    summary=dict(run=run,calls=len(raw),usd=cost.sum(),input_tokens=int(raw.input_tokens.sum()),
                 output_tokens=int(raw.output_tokens.sum()),first=raw.time_utc.min(),last=raw.time_utc.max())
    df=raw.merge(pd.DataFrame(items.values()).drop(columns="prompt"),on="id",validate="many_to_one")
    df["peer"]=(df.choice==df.higher_peer)
    df["self_choice"]=(np.where(df.choice=="B",1,-1)*df.self_diff>0)
    return df,summary


def estimates(x):
    tables=[]
    for tag,f in [(str(i),x[x.batch==i]) for i in BATCHES]+[("all",x)]:
        result=score(f)
        t=f[f.kind=="trade"]
        checks=f[f.kind=="control"]
        tables.append(dict(batch=tag,checks=int(checks.peer.sum()),trade=len(t),
                           peer=int(t.peer.sum()),**result))
    pd.DataFrame(tables).to_csv(DIR/"estimates.csv",index=False)
    print(pd.DataFrame(tables).to_string(index=False))


def checks(d,label):
    d=d.copy()
    d.loc[d.kind=="self_check","peer"]=d.self_choice
    stats=[]
    for kind,v in d.groupby("kind"):
        wide=v.pivot(index="id",columns="batch",values="peer")
        pair=v.groupby(["block","batch"]).peer.sum()
        stats.append(dict(sample=label,kind=kind,n=len(v),yes=v.peer.sum(),same_id=len(wide),
            repeat_consistent=wide.nunique(axis=1).eq(1).sum(),pairs=len(pair),
            inconsistent=pair.eq(1).sum(),both_choose=pair.eq(2).sum(),
            both_reject=pair.eq(0).sum(),answer_A=(v.choice=="A").sum()))
    return stats


def logit_draws(x,reps=4000):
    # Vectorized, unpenalized Newton for each matched bootstrap sample.
    # Discard singular and divergent fits, retain and report their frequency.
    key=x[x.kind=="trade"].sort_values(["block","id","batch"])
    keys=key.drop_duplicates("id")
    blocks=keys.drop_duplicates("block")
    rng=np.random.default_rng(850119)
    w=np.zeros((reps,len(blocks)))
    for r,ix in blocks.groupby("ratio").indices.items():
        w[:,ix]=rng.multinomial(len(ix),np.ones(len(ix))/len(ix),size=reps)
    W=np.repeat(w,2,axis=1)
    X=np.column_stack([np.ones(len(keys)),keys.self_diff/12,keys.peer_diff/12])
    estimates={}
    for tag,f in [(str(b),key[key.batch==b]) for b in BATCHES]+[("all",key)]:
        y=f.choice.eq("B").to_numpy(float).reshape(len(keys),-1).mean(1)
        beta=np.zeros((reps,3))
        for _ in range(34):
            pr=expit(beta@X.T)
            grad=(W*(pr-y))@X
            h=((W*pr*(1-pr))@(X[:,:,None]*X[:,None,:]).reshape(len(X),-1)).reshape(-1,3,3)
            step=np.linalg.solve(h+np.eye(3)*1e-12,grad[:,:,None])[:,:,0]
            beta-=step/np.maximum(1,np.abs(step).max(axis=1,keepdims=True)/5)
        good=(np.linalg.eigvalsh(h)[:,0]>1e-7)&(np.abs(grad).max(1)<1e-6)&(beta[:,1]>1e-6)
        estimates[tag]=np.divide(beta[:,2],beta[:,1],where=good,out=np.full(reps,np.nan))
    t=pd.DataFrame(estimates)
    for a,b in combinations(["1","2","3"],2):
        t[b+"-"+a]=t[b]-t[a]
    t.to_csv(DIR/"bootstrap.csv",index=False)
    print("valid out of",reps)
    print(pd.concat([t.count(),t.quantile([.025,.05,.95,.975]).T],axis=1))


def run_all():
    x,a=audit(RUN,questions(),661900)
    z,b=audit(RUN2,boundary(),SEED)
    p,c=audit(RUN3,reordered(),SEED3)
    assert pd.concat([x,z,p]).response_digest.is_unique
    print(a,b,c)
    (DIR/"usage.json").write_text(json.dumps([a,b,c],indent=2)+"\n",encoding="utf8")
    estimates(x)
    rep=pd.DataFrame(checks(x,"original")+checks(z,"boundary")+checks(p,"position"))
    print(rep.to_string(index=False))
    rep.to_csv(DIR/"repeatability.csv",index=False)
    for name,d,keys in [("original",x[x.kind=="trade"],["ratio"]),
                        ("boundary",z[z.gain>0],["cost","gain"])]:
        tmp=d.groupby(keys).peer.agg(["size","sum","mean"])
        print(tmp)
        tmp.to_csv(DIR/(name+"_rates.csv"))
        d.groupby(keys+["spread","own"]).peer.agg(["sum","size","mean"]).to_csv(DIR/(name+"_subgroups.csv"))
    def first_changes(text):
        lines=text.splitlines()
        return lines[1].split(": ")[1].split(",")[0]!=lines[2].split(": ")[1].split(",")[0]
    pt=p[p.kind=="trade"].copy()
    pt["first_changes"]=pt.prompt.map(first_changes)
    tab=pt.groupby(["batch","first_changes"]).peer.agg(["sum","size","mean"])
    print(tab)
    tab.to_csv(DIR/"position_rates.csv")
    for name,d in [("original",x),("boundary",z),("position",p)]:
        d[["batch","id","block","kind","choice","ratio","gain","spread","own","higher_peer","self_diff",
           "peer_diff","peer","self_choice"]].to_csv(DIR/(name+"_answers.csv"),index=False)
    logit_draws(x)


if __name__=="__main__":
    run_all()
