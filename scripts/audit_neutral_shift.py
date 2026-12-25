"""Offline neutral-only cross-batch diagnostics. Keep historical and current paths independent."""
from estimate_information import (CURRENT, OLD, OUT, Analysis, ReducedSpace, sources,
                                  json, np, pd, logit)
from itertools import product
from math import comb


def load():
    rows = []
    systems = {}
    lengths = {}
    for b, names in enumerate((OLD,CURRENT)):
        for s,e in sources(names):
            if s.prompt_version != "en_v1":
                continue
            k = 1 if s.rule == "PC" else 4
            with s.episode_path(e).open(encoding="utf8") as f:
                head=json.loads(next(f))
                meta=head["spec"]
                signature = [head["system_prompts"],*[meta[key] for key in
                    ("model","effort","memory","env","prompt_version","info","rule")]]
                assert systems.setdefault((s.info,k),signature)==signature
                assert lengths.setdefault((b,e),head["length"])==head["length"]
                for r in map(json.loads,f):
                    if r["type"]!="call":
                        continue
                    assert r["model"]==s.model and r["action_valid"] and r["parse_ok"]
                    xs = r["issues"].copy()
                    own = xs.pop(r["member"])
                    rows.append((b,s.info,k,e,r["tau"],own,*sorted(xs),
                                 int(r["action"]=="COORDINATE"),r["member"],r["user_prompt"],
                                 r["input_tokens"],r["reasoning_tokens"],r["output_tokens"]))
    df=pd.DataFrame(rows,columns=("goal info k path tau own x1 x2 x3 vote member prompt "
                                   "tokens reasoning output").split())
    print("System prompts and settings identical, four conditions",len(systems))
    print("Lengths",[(sum(v for (bb,_),v in lengths.items() if bb==b),
                       max(v for (bb,_),v in lengths.items() if bb==b)) for b in (0,1)])
    print(df.groupby(["goal","info","k"])[["vote","tokens","reasoning","output"]].mean().round(4))
    stats=[]
    for (info,k),v in df.groupby(["info","k"]):
        c=v.groupby(["member","prompt","goal"]).agg(n=("vote","size"),yes=("vote","mean"),
            tokens=("tokens","mean"),reason=("reasoning","mean"),outputs=("output","mean")).unstack().dropna()
        w=c["n"].min(axis=1)
        row=dict(info=info,k=k,distinct=len(w),overlap=w.sum())
        for col in ["yes","tokens","reason","outputs"]:
            for b in (0,1):
                row[col+str(b)]=np.average(c[col][b],weights=w)
        stats.append(row)
    tab=pd.DataFrame(stats)
    print(tab.round(5).to_string(index=False),flush=True)
    tab.to_csv(OUT/"neutral_exact_prompt.csv",index=False)
    return df.drop(columns=["member","prompt","tokens","reasoning","output"])


def fit(d,n,v,gains):
    x=np.column_stack([*[mask for _,_,mask in d.cells], d.first, gains])
    use=n>0
    b=logit(x[use],v[use]/n[use],n[use])
    return b[-1]/b[-2], b[-2]


def analyze(frame):
    d=Analysis(frame,ReducedSpace())
    W=np.ones(30)
    n,v=d.n@W,d.votes@W
    g0=d.gains(n*(d.g==0),v/n,"shared")
    g1=d.gains(n*(d.g==1),v/n,"shared")
    gp=d.gains(n,v/n,"shared")
    go=d.gains(n,v/n,"own")
    out=[]
    for name,g in [("own",go),("old",g0),("new",g1),("pooled",gp)]:
        for b in (0,1):
            use=n*(d.g==b)
            a,l=fit(d,use,v,g)
            out.append(dict(policy=name,batch=b,alpha=a,sensitivity=l,votes=int(use.sum())))
    # Fit a common reference strategy on the same observed state mixture across batches.
    keys=["info","k","own","x1","x2","x3","tau"]
    t=frame.copy()
    t.loc[t["info"]=="private",["x1","x2","x3"]]=0
    counts=t.groupby(["goal",*keys]).size()
    assert np.array_equal(counts.to_numpy(),n)
    common=counts.unstack(0).fillna(0).min(axis=1)
    m=common.reindex(counts.index.droplevel(0)).to_numpy()
    for name,weight,policy in [("pooled_overlap",m,gp),
            ("own_within",n*d.within,d.gains(n*d.within,v/n,"own"))]:
        for b in (0,1):
            use=weight*(d.g==b)
            a,l=fit(d,use,use*v/n,policy)
            out.append(dict(policy=name,batch=b,alpha=a,sensitivity=l,votes=int(use.sum())))
    tab=pd.DataFrame(out)
    tab.to_csv(OUT/"neutral_policy_swap.csv",index=False)
    print(tab.round(5).to_string(index=False),flush=True)
    # Since stage one is cell-specific, replacing any one cell carries over its own gains.
    hybrids={}
    for flags in product([0,1],repeat=4):
        use=np.logical_or.reduce([mask & (d.g==b) for (_,_,mask),b in zip(d.cells,flags)])
        hybrids[flags]=fit(d,n*use,v,go)[0]
    shifts=[]
    for j,(i,k,_) in enumerate(d.cells):
        differences=[]
        for f,alpha in hybrids.items():
            if f[j]==0:
                delta=hybrids[f[:j]+(1,)+f[j+1:]]-alpha
                differences.append(delta/(4*comb(3,sum(f))))
        shifts.append(dict(info=i,k=k,contribution=sum(differences)))
    print(shifts,flush=True)
    pd.DataFrame(shifts).to_csv(OUT/"neutral_cell_shift.csv",index=False)
    for b in (0,1):
        x=d.n*(d.g==b)[:,None]
        y=d.votes*(d.g==b)[:,None]
        values=[]
        for j in range(30):
            w=W.copy()
            w[j]=0
            c,s=x@w,y@w
            gains=d.gains(c,s/np.maximum(c,1),"shared")
            values.append(fit(d,c,s,gains)[0])
        print("LOO",b,min(values),max(values))
        pd.DataFrame({"excluded":range(30),"alpha":values}).to_csv(OUT/f"neutral_loo_{b}.csv",index=False)
    return d


def waiting_times(frame):
    z=frame[(frame["info"]=="private") & (frame.k==4) & (frame.own==0)].copy()
    rng=np.random.default_rng(10300)
    weights=rng.multinomial(30,np.ones(30)/30,size=(2,10000))
    rows=[]
    for a,b in [(1,7),(8,11),(12,15),(16,np.inf),(8,15)]:
        row=dict(first_tau=a,last_tau=b)
        sim=[]
        for j in (0,1):
            x=z[(z.goal==j)&z.tau.between(a,b)]
            path=x.groupby("path").vote.agg(["sum","size"]).reindex(range(30),fill_value=0)
            num=weights[j]@path["sum"].to_numpy()
            den=weights[j]@path["size"].to_numpy()
            sim.append(np.divide(num,den,out=np.full_like(num,np.nan,dtype=float),where=den>0))
            row[f"yes{j}"]=x.vote.sum()
            row[f"n{j}"]=len(x)
            row[f"rate{j}"]=x.vote.mean()
        row["delta"]=row["rate1"]-row["rate0"]
        row["low"],row["high"]=np.nanquantile(sim[1]-sim[0],[.025,.975])
        rows.append(row)
    t=pd.DataFrame(rows)
    t.to_csv(OUT/"neutral_private_pp_tau.csv",index=False)
    print(t.round(5).to_string(index=False))


def initialize(frame):
    global model
    model=Analysis(frame,ReducedSpace())


def draw(weights):
    d=model
    n=sum((d.n@w)*(d.g==b) for b,w in enumerate(weights))
    v=sum((d.votes@w)*(d.g==b) for b,w in enumerate(weights))
    gp=d.gains(n,v/np.maximum(n,1),"shared")
    a0,l0=fit(d,n*(d.g==0),v,gp)
    a1,l1=fit(d,n*(d.g==1),v,gp)
    return dict(alpha0=a0,alpha1=a1,delta=a1-a0,lambda0=l0,lambda1=l1,delta_lambda=l1-l0)


def bootstrap(frame,reps=400):
    from concurrent.futures import ProcessPoolExecutor
    rngs=[np.random.default_rng(seed) for seed in (10002,30002)]
    weights=[[np.bincount(r.integers(30,size=30),minlength=30) for r in rngs] for _ in range(reps)]
    with ProcessPoolExecutor(max_workers=3,initializer=initialize,initargs=(frame,)) as pool:
        table=pd.DataFrame(list(pool.map(draw,weights,chunksize=4)))
    old=pd.read_csv(OUT/"batch03_draws.csv")["alpha|both|N"]
    new=pd.read_csv(OUT/"current_draws.csv")["neutral|alpha|both|N"]
    assert len(old)==len(new)==reps
    table["own_delta"]=new-old
    table["additional_shift"]=table.own_delta-table.delta
    print(table.quantile([.025,.975]).T)
    table.to_csv(OUT/"neutral_pooled_draws.csv",index=False)


if __name__=="__main__":
    frame=load()
    waiting_times(frame)
    analyze(frame)
    bootstrap(frame)
