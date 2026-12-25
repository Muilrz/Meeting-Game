"""Check estimation bias at multiple known alphas. Also compare a plug-in policy update."""
from preference_compare import DIR, np, pd, neutral, Analysis, ReducedSpace, fit, expit, ProcessPoolExecutor
from neutral_permutation import DEST, design, coefs
from estimate_information import dp
import neutral_recovery as sim

TRUTHS=(0.,.3,.5,.7,1.)

def init():
    global s,b,idx
    s=ReducedSpace()
    b=np.load(DEST/"pooled_coefs.npy")
    pr=s.full
    idx=np.stack([s.inverse[dp.state_index(pr,np.roll(pr.own[:,s.keep].T,-j,axis=1),s.tau)]
                  for j in range(4)])


def improve(d,n,y,g,public=False):
    """One structural policy update after the original two stages. Do not impose convergence."""
    h=2 if public else 0
    X=design(d,g)[:,h:]
    use=(d.info=="public") if public else np.ones(len(n),bool)
    beta=coefs(X,n*use,y)
    gains=g.copy()
    for j,(i,k,m) in enumerate(d.cells):
        if j<h: continue
        private=i=="private"
        cols=[*range(9),12] if private else slice(None)
        from estimate_information import logit
        first=logit(d.x[m][:,cols],y[m],n[m],ridge=1e-4)
        values=s.predict(first,k,private)
        p=expit(beta[j-h]+beta[-3]*(s.tau==1)+values@beta[-2:])
        q=1-np.prod(1-p[idx],axis=0) if k==1 else np.prod(p[idx],axis=0)
        q[s.tau==0]=0
        gains[m]=s.values(q,private)[d.grid_ix[m]]
    return fit(d,n,y,gains,"public" if public else "both")


def run_truth(a):
    init()
    p,g=sim.solve(s,a,b)
    np.savez_compressed(DIR/f"policy_{a:.1f}.npz",p=p,g=g)
    return a


def measure(d,w,oracle=None):
    n=d.n@w
    y=(d.votes@w)/np.maximum(n,1)
    g=d.gains(n,y,"shared")
    results={key:fit(d,n,y,g,key) for key in
             ("both","public","pc","pp","public_scale","both_scale","time_scale")}
    results["update"]=improve(d,n,y,g)
    results["public_update"]=improve(d,n,y,g,True)
    if oracle is not None:
        target=np.zeros_like(g)
        for j,(i,k,m) in enumerate(d.cells):
            target[m]=oracle[j,d.grid_ix[m]]
        results["known_gains"]=fit(d,n,y,target,"both")
    return results


def part(args):
    a,first,reps=args
    data=np.load(DIR/f"policy_{a:.1f}.npz")
    p,g=data["p"],data["g"]
    sim.init(p,g)
    rows=[]
    for j in range(first,first+reps):
        seed=223451+j
        f=sim.simulate(s,None,30,seed)
        d=Analysis(f,s)
        for m,r in measure(d,np.ones(30),g).items():
            rows.append(dict(truth=a,rep=j,method=m,**r))
    return rows


def run(reps=40):
    DIR.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        print(list(pool.map(run_truth,TRUTHS)),flush=True)
    init()
    x=neutral()
    actual=[]
    for j in (0,1):
        for m,r in measure(Analysis(x[x.goal==j],s),np.ones(30)).items():
            actual.append(dict(batch=j,method=m,**r))
    pd.DataFrame(actual).to_csv(DIR/"actual.csv",index=False)
    args=[(a,j,min(5,reps-j)) for j in range(0,reps,5) for a in TRUTHS]
    rows=[]
    with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
        for i,r in enumerate(pool.map(part,args),1):
            rows.extend(r)
            if i%5==0:
                print("completed",i,flush=True)
                df=pd.DataFrame(rows)
                df.to_csv(DIR/"recovery.csv",index=False)
    df["err2"]=(df.alpha-df.truth)**2
    t=df.groupby(["method","truth"]).agg(avg=("alpha","mean"),sd=("alpha","std"),
              rmse=("err2",lambda x:np.sqrt(x.mean())),reps=("alpha","count"))
    print(t.avg.unstack().round(3))
    t.to_csv(DIR/"recovery_summary.csv")


if __name__=="__main__":
    run()
