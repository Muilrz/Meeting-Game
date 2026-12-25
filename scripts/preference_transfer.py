"""Transfer neutral public models across batches, without using target decisions during fitting."""
from preference_compare import DIR, np, pd, neutral, ReducedSpace, Analysis, fit, logit


def run():
    DIR.mkdir(exist_ok=True,parents=True)
    f=neutral()
    d=Analysis(f.loc[f["info"]=="public"],ReducedSpace())
    n=d.n.sum(1)
    y=d.votes.sum(1)/n
    results=[]
    for src in (0,1):
        tr=d.g==src
        nt=n*tr
        # No rows in private conditions. Fit only the public probability models.
        g=np.zeros((len(n),2))
        for i,k,m in d.cells[2:]:
            beta=logit(d.x[m],y[m],nt[m],ridge=1e-4)
            g[m]=d.space.predict(beta,k,False)[d.grid_ix[m]]
        u,v=g.T
        m1=(d.k==1).astype(float)
        m4=1-m1
        X=np.column_stack([m1,m4,d.first])
        sep=np.column_stack([m1,m4,d.first*m1,d.first*m4])
        alpha=fit(d,nt,y,g,"public_scale")["alpha"]
        model={
            "self":np.column_stack([sep,m1*u,m4*u]),
            "common":np.column_stack([X,u,v]),
            "rule_scale":np.column_stack([X,m1*(u+alpha*v),m4*(u+alpha*v)]),
            "rule_slopes":np.column_stack([X,m1*u,m1*v,m4*u,m4*v]),
            "split":np.column_stack([sep,m1*u,m1*v,m4*u,m4*v])}
        pred={}
        fits={}
        for key,x in model.items():
            b=logit(x[tr],y[tr],n[tr])
            fits[key]=b
            z=x@b
            pred[key]=(np.logaddexp(0,z[~tr])@d.n[~tr]-z[~tr]@d.votes[~tr])
        tot=d.n[~tr].sum(0)
        weights=np.random.default_rng(27+src).multinomial(30,np.ones(30)/30,size=10000)
        for name,loss in pred.items():
            diff=loss-pred["rule_scale"]
            boot=(weights@diff)/(weights@tot)
            b=fits[name]
            row=dict(train=src,test=1-src,model=name,train_votes=int(nt.sum()),test_votes=int(tot.sum()),
                  loss=loss.sum()/tot.sum(),diff=diff.sum()/tot.sum(),
                  low=np.quantile(boot,.025),high=np.quantile(boot,.975))
            if name in ("rule_slopes","split"):
                row.update(alpha_pc=b[-3]/b[-4],alpha_pp=b[-1]/b[-2],lambda_pc=b[-4],lambda_pp=b[-2])
            if name=="rule_scale":
                row.update(alpha_pc=alpha,alpha_pp=alpha,lambda_pc=b[-2],lambda_pp=b[-1])
            results.append(row)
    r=pd.DataFrame(results)
    print(r.round(5).to_string(index=False))
    r.to_csv(DIR/"transfer.csv",index=False)
    draws=pd.read_csv(DIR/"draws.csv")
    table=pd.read_csv(DIR/"comparison.csv").query("metric=='alpha'").set_index("method")
    for j in ("old","new"):
        gap=draws["pp.alpha."+j]-draws["pc.alpha."+j]
        print(j,table.loc["pp",j]-table.loc["pc",j],np.quantile(gap,[.025,.975]))


if __name__=="__main__":
    run()
