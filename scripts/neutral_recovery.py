"""Synthetic recovery under the project's own logit fixed point. No API."""
from neutral_permutation import DEST, neutral, design, coefs
from estimate_information import Analysis, ReducedSpace, dp, np, pd, expit
from concurrent.futures import ProcessPoolExecutor
from meeting_game.episode import draw_episode

CELLS=[("private",1),("private",4),("public",1),("public",4)]


def solve(s,alpha,b):
    pr=s.full
    # For each representative state, choose each member in turn as focal member.
    xs=pr.own[:,s.keep].T
    idx=np.stack([s.inverse[dp.state_index(pr,np.roll(xs,-j,axis=1),s.tau)] for j in range(4)])
    policy=[]
    for j,(info,k) in enumerate(CELLS):
        p=np.full(len(s.tau),.2)
        for iteration in range(500):
            q=1-np.prod(1-p[idx],axis=0) if k==1 else np.prod(p[idx],axis=0)
            q[s.tau==0]=0
            g=s.values(q,info=="private")
            update=expit(b[j]+b[4]*(s.tau==1)+b[5]*(g[:,0]+alpha*g[:,1]))
            gap=np.max(abs(update-p))
            if gap<1e-7:
                break
            p+=(update-p)*(.5 if iteration<100 else .15)
        if gap>=1e-7:
            raise ValueError((info,k,alpha,gap))
        policy.append((p,g))
        print('solved',info,k,alpha,iteration,round(gap,10),flush=True)
    return np.stack([a for a,_ in policy]),np.stack([g for _,g in policy])


def simulate(s,p,npaths,seed,base=None):
    rng=np.random.default_rng(seed)
    if base is None:
        lengths=rng.geometric(.02,npaths)
        shock=rng.random((lengths.max(),npaths,4))<.1
    else:
        data=[draw_episode(base,e,4,.98) for e in range(npaths)]
        lengths=np.array([e.length for e in data])
        shock=np.zeros((lengths.max(),npaths,4),bool)
        for j,e in enumerate(data):
            shock[:e.length,j]=e.uniforms[:,:4]<.1
    x=np.zeros((4,npaths,4),int)
    t=np.zeros((4,npaths),int)
    result=[]
    for period in range(len(shock)):
        alive=np.flatnonzero(lengths>period)
        a=x[:,alive]
        tau=t[:,alive]
        y=np.minimum(a,6)
        ix=((y[:,:,0]*7+y[:,:,1])*7+y[:,:,2])*7+y[:,:,3]
        ix=ix*16+np.minimum(tau,15)
        prob=lookup[np.arange(4)[:,None],ix]
        votes=(rng.random(prob.shape)<prob)&(tau[:,:,None]>0)
        meet=votes.sum(2)>=np.array([1,4,1,4])[:,None]
        c,l=np.nonzero(tau>0)
        if len(c):
            result.append(np.column_stack((c,tau[c,l],a[c,l],votes[c,l])))
        x[:,alive]=(a+shock[period,alive])*(~meet[:,:,None])
        t[:,alive]=(tau+1)*(~meet)
    r=np.vstack(result)
    x=r[:,2:6]
    others=np.stack([np.sort(np.delete(x,i,axis=1),axis=1) for i in range(4)],axis=1)
    frame=pd.DataFrame(others.reshape(-1,3),columns=["x1","x2","x3"])
    frame["goal"]="N"
    frame["path"]=0  # only point estimates, path labels unused
    frame["info"]=np.repeat(np.where(r[:,0]<2,"private","public"),4)
    frame["k"]=np.repeat(np.where(r[:,0]%2,4,1),4)
    frame["tau"]=np.repeat(r[:,1],4)
    frame["own"]=x.ravel()
    frame["vote"]=r[:,6:].ravel()
    return frame


def init(p,g):
    global sp,oracle,lookup
    sp=ReducedSpace()
    oracle=g
    pr=sp.full
    lookup=np.stack([p[:,sp.inverse[dp.state_index(pr,np.roll(pr.own.T,-j,axis=1),pr.tau)]]
                     for j in range(4)],axis=2)
    assert pr.sp.n_tau==16 and pr.sp.x_max==6


def one(args):
    npaths,seed,base=args
    frame=simulate(sp,None,npaths,seed,base)
    d=Analysis(frame,sp)
    n=d.n.sum(1)
    y=d.votes.sum(1)/n
    g=np.zeros((len(n),2))
    for j,(i,k,m) in enumerate(d.cells):
        assert (i,k)==CELLS[j]
        g[m]=oracle[j,d.grid_ix[m]]
    ref=coefs(design(d,g),n,y)
    est=coefs(design(d,d.gains(n,y,"shared")),n,y)
    return dict(npaths=npaths,seed=seed,base=base or 0,votes=len(frame),alpha=est[-1]/est[-2],
                sensitivity=est[-2],oracle_alpha=ref[-1]/ref[-2],oracle_lambda=ref[-2])


def run(reps=120):
    DEST.mkdir(exist_ok=True,parents=True)
    s=ReducedSpace()
    d=Analysis(neutral().assign(goal="N"),s)
    n=d.n.sum(1)
    y=d.votes.sum(1)/n
    b=coefs(design(d,d.gains(n,y,"shared")),n,y)
    print('coefficients',b,flush=True)
    p,g=solve(s,.7,b)
    tasks=[(n,912000+1000*n+j,None) for n in (30,120) for j in range(reps)]
    tasks.extend((30,717000+j,base) for base in (10000,30000) for j in range(40))
    with ProcessPoolExecutor(max_workers=3,initializer=init,initargs=(p,g)) as pool:
        rows=[]
        for j,t in enumerate(pool.map(one,tasks,chunksize=4),1):
            rows.append(t)
            if j%40==0:
                df=pd.DataFrame(rows)
                df.to_csv(DEST/"synthetic_recovery.csv",index=False)
                print(j,df.groupby(["npaths","base"])[["alpha","oracle_alpha"]].agg(["mean","std"]).round(4),flush=True)


if __name__=="__main__":
    run()
