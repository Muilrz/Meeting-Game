"""Public PC, K2 and PP point predictions using Task 3's linear intercept interpolation."""
from neutral_permutation import DEST, neutral, design, coefs
from estimate_information import Analysis, ReducedSpace, dp, np, pd, expit, OUT


def public(s,b,alpha,k):
    pr=s.full
    xs=pr.own[:,s.keep].T
    idx=np.stack([s.inverse[dp.state_index(pr,np.roll(xs,-j,axis=1),s.tau)] for j in range(4)])
    w=(k-1)/3
    intercept=(1-w)*b[2]+w*b[3]
    base=intercept+b[4]*(s.tau==1)
    p=np.full(len(s.tau),.2)
    for _ in range(500):
        v=p[idx]
        if k==4:
            q=np.prod(v,axis=0)
        else:
            q=1-np.prod(1-v,axis=0)
            if k==2:
                for j in range(4):
                    q-=v[j]*np.prod(1-np.delete(v,j,axis=0),axis=0)
        q=np.clip(q,0,1)
        q[s.tau==0]=0
        g=s.values(q,False)
        update=expit(base+b[5]*(g[:,0]+alpha*g[:,1]))
        if np.max(abs(p-update))<1e-7:
            break
        p=.5*(p+update)
    else:
        raise RuntimeError("Fixed point did not converge")
    occ=dp.occupancy(s.pr,q)
    return (s.payoffs.sum(0)*(1-q))@occ,q@occ

def run():
    DEST.mkdir(exist_ok=True,parents=True)
    f=neutral()
    s=ReducedSpace()
    rows=[]
    actual=pd.read_csv(OUT.parent/"or4ai_formal_public_v1"/"cells.csv")
    for tag,frame in [("old",f[f.goal==0]),("new",f[f.goal==1]),("pool",f)]:
        d=Analysis(frame.assign(goal='N'),s)
        n=d.n.sum(1)
        y=d.votes.sum(1)/n
        b=coefs(design(d,d.gains(n,y,"shared")),n,y)
        for a in ([b[-1]/b[-2]] if tag!="pool" else [.4,.59648256,.70882515,.87]):
            row=dict(calibration=tag,alpha=a,sensitivity=b[-2],votes=len(frame))
            for k in (1,2,4):
                row[f"out{k}"],row[f"meet{k}"]=public(s,b,a,k)
            row["K2_minus_PC"]=row["out2"]-row["out1"]
            rows.append(row)
    tab=pd.DataFrame(rows)
    print(tab.round(5).to_string(index=False))
    print(actual[actual.goal=="N"][["k","output_per_round","meeting_rate"]])
    tab.to_csv(DEST/"public_rules.csv",index=False)

if __name__=="__main__":
    run()
