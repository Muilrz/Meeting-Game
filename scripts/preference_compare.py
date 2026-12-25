"""Compare neutral estimators without tying alpha across batches. Offline."""
from neutral_permutation import DEST, neutral, Analysis, ReducedSpace, np, pd, logit
from estimate_information import expit
from concurrent.futures import ProcessPoolExecutor
from scipy.optimize import minimize
import argparse

DIR=DEST.parent/"preference"
MODES=("both","public","pc","pp","both_scale","public_scale","time_scale")
LABELS=("private1","private4","public1","public4")


def fit(d,n,y,g,name):
    masks=np.column_stack([m for i,k,m in d.cells]).astype(float)
    cols={"pc":[2],"pp":[3],"public":[2,3],"public_scale":[2,3]}.get(name,list(range(4)))
    use=(masks[:,cols].sum(axis=1)>0)&(n>0)
    m=masks[use][:,cols]
    X=np.column_stack([m,d.first[use]]).astype(float)
    if name=="time_scale":
        # Private information: allow extra time effects by threshold.
        X=np.column_stack([X,m[:,0,None]*d.x[use,5:9],m[:,1,None]*d.x[use,5:9]])
    u,v=g[use].T
    wt=n[use]/n[use].sum()
    z=y[use]
    start=logit(np.column_stack([X,u,v]),z,wt)
    if name.endswith("scale"):
        h=X.shape[1]
        def obj(b):
            l=m@b[h:-1]
            t=u+b[-1]*v
            pred=X@b[:h]+l*t
            err=wt*(expit(pred)-z)
            return wt@(np.logaddexp(0,pred)-z*pred),np.r_[X.T@err,m.T@(err*t),err@(v*l)]
        res=minimize(obj,np.r_[start[:-2],np.full(len(cols),start[-2]),start[-1]/start[-2]],
                     method="L-BFGS-B",jac=True,bounds=[(None,None)]*h+[(1e-5,None)]*len(cols)+[(None,None)],
                     options={"ftol":1e-13,"gtol":1e-8,"maxiter":500})
        if not res.success:
            raise RuntimeError(res.message)
        alpha=res.x[-1]
        slopes=res.x[h:-1]
        pred=X@res.x[:h]+(m@slopes)*(u+alpha*v)
    else:
        slopes=np.full(len(cols),start[-2])
        alpha=start[-1]/start[-2]
        pred=X@start[:-2]+u*start[-2]+v*start[-1]
    ll=wt@(np.logaddexp(0,pred)-z*pred)
    return dict(alpha=alpha,loss=ll,votes=int(n[use].sum()),
                **{LABELS[j]:val for j,val in zip(cols,slopes)})


def evaluate(d,w):
    n=d.n@w
    y=(d.votes@w)/np.maximum(1,n)
    g=d.gains(n,y,"shared")
    return {key:fit(d,n,y,g,key) for key in MODES}


def init(frames):
    global ds
    s=ReducedSpace()
    ds=[Analysis(f,s) for f in frames]


def draw(ws):
    out={}
    for tag,d,w in zip(["old","new"],ds,ws):
        for name,row in evaluate(d,w).items():
            for key,val in row.items():
                out[f"{name}.{key}.{tag}"]=val
    return out


def run(reps):
    DIR.mkdir(parents=True,exist_ok=True)
    f=neutral()
    frames=[f[f.goal==j] for j in range(2)]
    init(frames)
    obs=draw([np.ones(30)]*2)
    for key in MODES:
        print(key,[round(v,5) for k,v in obs.items() if k.startswith(key+".")],flush=True)
    assert np.allclose([obs["both.alpha.old"],obs["both.alpha.new"]],[.70882515,.59648256])
    if not reps:
        return
    gens=[np.random.default_rng(i) for i in (10002,30002)]
    weights=[[np.bincount(r.integers(30,size=30),minlength=30) for r in gens] for _ in range(reps)]
    rows=[]
    with ProcessPoolExecutor(max_workers=4,initializer=init,initargs=(frames,)) as pool:
        for j,t in enumerate(pool.map(draw,weights,chunksize=4),1):
            rows.append(t)
            if j%100==0:
                print("draw",j,flush=True)
    boot=pd.DataFrame(rows)
    boot.to_csv(DIR/"draws.csv",index=False)
    stats=[]
    for k in obs:
        if not k.endswith(".old"):
            continue
        method,key,_=k.split(".")
        k2=k[:-3]+"new"
        diff=boot[k2]-boot[k]
        stats.append(dict(method=method,metric=key,old=obs[k],new=obs[k2],
            old_low=boot[k].quantile(.025),old_high=boot[k].quantile(.975),
            new_low=boot[k2].quantile(.025),new_high=boot[k2].quantile(.975),
            delta=obs[k2]-obs[k],low=diff.quantile(.025),high=diff.quantile(.975),
            low90=diff.quantile(.05),high90=diff.quantile(.95)))
    t=pd.DataFrame(stats)
    t.to_csv(DIR/"comparison.csv",index=False)
    print(t[t.metric=="alpha"].round(4).to_string(index=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--reps",type=int,default=400)
    run(parser.parse_args().reps)
