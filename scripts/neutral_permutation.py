"""Offline neutral audit. Exchange complete paths between batches, refit both stages."""
from estimate_information import (Analysis, ReducedSpace, get_votes, CURRENT, OLD, OUT,
                                  np, pd, logit)
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

DEST=OUT / 'stability'
def neutral():
    frames=[]
    for b,src in enumerate((OLD,CURRENT)):
        x=get_votes(src)
        frames.append(x.loc[x.goal=="N"].assign(goal=b))
    return pd.concat(frames,ignore_index=True)

def design(d,gains):
    return np.column_stack([*[m for _,_,m in d.cells],d.first,gains])

def coefs(X,n,y):
    use=n>0
    return logit(X[use],y[use],n[use])

def init(frame):
    global d,shared
    d=Analysis(frame,ReducedSpace())
    n=d.n.sum(1)
    shared=design(d,d.gains(n,d.votes.sum(1)/n,"shared"))

def group_fit(n,v):
    y=v/np.maximum(n,1)
    X=design(d,d.gains(n,y,"shared"))
    b=coefs(X,n,y)
    c=coefs(shared,n,y)
    return np.array([b[-1]/b[-2],b[-2],c[-1]/c[-2],c[-2]])

def sample(idx):
    w=np.zeros(60)
    w[idx]=1
    a=w[:30]
    b=w[30:]
    old=(d.g==0)
    n=np.where(old,d.n@a,d.n@b)
    v=np.where(old,d.votes@a,d.votes@b)
    return np.r_[group_fit(n,v),group_fit(d.n.sum(1)-n,d.votes.sum(1)-v)]

def run(reps=999):
    DEST.mkdir(exist_ok=True,parents=True)
    data=neutral()
    init(data)
    n=d.n.sum(1)
    b=coefs(shared,n,d.votes.sum(1)/n)
    np.save(DEST/"pooled_coefs.npy",b)
    obs=sample(np.arange(30))
    print('observed',obs,'pooled',b,flush=True)
    np.testing.assert_allclose(obs[[0,4]],[.7088251473,.5964825619],atol=1e-6)
    rng=np.random.default_rng(702310)
    splits=[rng.choice(60,30,replace=False) for _ in range(reps)]
    with ProcessPoolExecutor(max_workers=4,initializer=init,initargs=(data,)) as pool:
        rows=[obs]
        for i,r in enumerate(pool.map(sample,splits,chunksize=5),1):
            rows.append(r)
            if i%200==0 or i==reps:
                table=pd.DataFrame(rows,columns=[f"{metric}_{j}" for j in (0,1) for metric in
                                                   ["alpha","lambda","fixed_alpha","fixed_lambda"]])
                for m in ("alpha","fixed_alpha"):
                    diff=table[m+"_1"]-table[m+"_0"]
                    print(i,m,diff[0],np.quantile(diff[1:],[.025,.975]),
                          (abs(diff[1:])>=abs(diff[0])).sum(),flush=True)
                table.to_csv(DEST/"permutation.csv",index=False)

if __name__=="__main__":
    run()
