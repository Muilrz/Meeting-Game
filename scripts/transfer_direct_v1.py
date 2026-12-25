"""Cross-batch neutral prediction using only training policies and slopes. No new calls."""
from preference_compare import neutral, ReducedSpace, Analysis, np,pd,logit
from run_direct_v1 import DIR


def transfer():
    frame=neutral()
    d=Analysis(frame,ReducedSpace())
    n=d.n.sum(1)
    y=d.votes.sum(1)/n
    est=pd.read_csv(DIR/"estimates.csv")
    raw=est.loc[est.batch=="all","alpha"].item()
    candidates={"original_unrestricted":raw,"zero":0.,"low":.125/24,
                "main_floor":.125,"benchmark":.7,"team":1.,"free":None}
    rows=[]
    path_rows=[]
    for src in (0,1):
        train=d.g==src
        g=d.gains(n*train,y,"shared")
        loss={}
        den={}
        for info,k,m in d.cells:
            region=info+str(k)
            a=m & train
            b=m & ~train
            X=np.column_stack([np.ones(len(n)),d.first])
            u,v=g.T
            for method,alpha in candidates.items():
                Z=np.column_stack([X,u,v]) if alpha is None else np.column_stack([X,u+alpha*v])
                beta=logit(Z[a],y[a],n[a])
                if alpha is None:
                    lam=beta[-2]
                    if lam<=0: raise ValueError('Free self coefficient not positive')
                    actual=beta[-1]/lam
                else:
                    if beta[-1]<0:
                        beta=np.r_[logit(X[a],y[a],n[a]),0.]
                    lam=beta[-1]
                    actual=alpha
                z=Z[b]@beta
                predicted=np.logaddexp(0,z)@d.n[b]-z@d.votes[b]
                loss[region,method]=predicted
                den[region]=d.n[b].sum(0)
                path_rows.append(dict(source=src,scope=region,method=method,alpha=actual,
                             sensitivity=lam,train=int(n[a].sum()),test=int(n[b].sum())))
        rng=np.random.default_rng(60029+src)
        w=rng.multinomial(30,np.ones(30)/30,size=10000)
        for scope in list(den)+["private","public","all"]:
            pools=[region for region in den if scope=="all" or region.startswith(scope)]
            num={tag:sum(loss[r,tag] for r in pools) for tag in candidates}
            nt=sum(den[r] for r in pools)
            for method in candidates:
                row=dict(train=src,test=1-src,scope=scope,method=method,n=int(nt.sum()),
                         loss=num[method].sum()/nt.sum())
                for ref in ("free","zero","benchmark"):
                    diff=num[method]-num[ref]
                    boot=(w@diff)/(w@nt)
                    row["vs_"+ref]=diff.sum()/nt.sum()
                    row[ref+"_low"],row[ref+"_high"]=np.quantile(boot,[.025,.975])
                rows.append(row)
    pd.DataFrame(path_rows).to_csv(DIR/"training.csv",index=False)
    t=pd.DataFrame(rows)
    t.to_csv(DIR/"transfer.csv",index=False)
    print(t.pivot(index=["train","scope"],columns="method",values="loss").round(5).to_string())
    print(t.query('scope=="all" and method=="low"').round(5).to_string(index=False))


if __name__=="__main__":
    transfer()
