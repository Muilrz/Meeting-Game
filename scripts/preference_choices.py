"""Offline generator and scorer. No API client. One independent choice per prompt."""
import argparse
import json
from itertools import product
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import linprog, minimize
from scipy.special import expit

OUT=Path(__file__).resolve().parents[1]/"results/or4ai_information/preference"
FRAMES={
    "direct":"You alone select which of two plans is implemented.",
    "PC":"The team switches from its default plan if at least one of four members votes to switch. Consider only the case where all three others vote to keep the default. Your vote determines the plan.",
    "PP":"The team switches from its default plan only if all four members vote to switch. Consider only the case where all three others vote to switch. Your vote determines the plan."
}
RATIOS=(.125,.25,.375,.5,.625,.75,.875,1.25)


def generate():
    rng=np.random.default_rng(69204)
    rows=[]
    cases=[]
    for r,g,spread,own in product(RATIOS,(12,24),("one","three"),(36,84)):
        delta=np.zeros(4)
        delta[0]=-r*g
        if spread=="one":
            delta[rng.integers(1,4)]=g
        else:
            delta[1:]=g/3
        cases.append(("trade",r,g,spread,np.array([own,60,60,60]),delta))
    for j in range(4):
        cases.append(("control",None,None,"all",np.array([60,60,60,60]),np.roll([3,2,1,4],j)))
    for block,(kind,r,g,spread,base,delta) in enumerate(cases):
        for frame in FRAMES:
            for flip in (False,True):
                left,right=base,base+delta
                if flip: left,right=right,left
                # Balance default identity independently of initial own wealth within each price and scale.
                if frame!="direct":
                    switch_right=bool((block%2) ^ ((block//2)%2) ^ flip)
                    status=(" Plan A is the default and plan B is the switch." if switch_right
                            else " Plan B is the default and plan A is the switch.")
                else:
                    switch_right=None
                    status=""
                fmt=lambda x:", ".join(f"{v:g}" for v in x)
                prompt=("You are member 1 of a four-member project. "+FRAMES[frame]+status+
                        " The following numbers give exact final outputs in the order you, member 2, member 3, member 4."
                        " No later action, uncertainty or further interaction is possible.\nPlan A: "+fmt(left)+
                        "\nPlan B: "+fmt(right)+"\nChoose the plan you want implemented. Reply with A or B only.")
                rows.append(dict(id=f"q{len(rows):04d}",block=block,kind=kind,frame=frame,ratio=r,
                                 gain=g,spread=spread,own=int(base[0]),higher_peer="A" if flip else "B",
                                 switch_right=switch_right,self_diff=float(right[0]-left[0]),
                                 peer_diff=float(sum(right[1:]-left[1:])),prompt=prompt))
    rng.shuffle(rows)
    return rows


def export():
    OUT.mkdir(parents=True,exist_ok=True)
    data=generate()
    with (OUT/"choices.jsonl").open("w",encoding="utf8") as f:
        for row in data:
            f.write(json.dumps({"id":row["id"],"prompt":row["prompt"]})+"\n")
    pd.DataFrame(data).drop(columns="prompt").to_csv(OUT/"choice_key.csv",index=False)


def score(df):
    # A/B order intercept plus a default/switch effect for voting frames.
    z=df[df.kind=="trade"].copy()
    cols=[np.ones(len(z))]
    if z.frame.iloc[0]!="direct":
        cols.append(np.where(z.switch_right==True,1.,-1.))
    cols.extend([z.self_diff/12,z.peer_diff/12])
    X=np.column_stack(cols)
    y=(z.choice=="B").to_numpy(float)
    if np.linalg.matrix_rank(X)<X.shape[1]:
        return {"status":"rank_deficient"}
    # A nonzero weak separator means no finite unconstrained logistic MLE.
    M=(2*y-1)[:,None]*X
    sep=linprog(-M.sum(0),A_ub=-M,b_ub=np.zeros(len(M)),bounds=(-1,1),method="highs")
    if not sep.success or sep.fun < -1e-7:
        return {"status":"separation_or_lp_error"}
    def obj(b):
        q=X@b
        return (np.logaddexp(0,q)-y*q).mean(),X.T@(expit(q)-y)/len(y)
    fit=minimize(obj,np.zeros(X.shape[1]),method="BFGS",jac=True,options={"gtol":1e-8})
    if np.max(abs(fit.jac))>1e-6 or fit.x[-2]<=1e-6:
        return {"status":"nonpositive_self_or_failed_fit"}
    return dict(status="point_estimate_only",alpha=fit.x[-1]/fit.x[-2],
                lambda_per_output=fit.x[-2]/12,position=fit.x[0],
                switch=fit.x[1] if X.shape[1]==4 else None)


def read_choices(path):
    resp=pd.read_csv(path,dtype=str)
    key=pd.DataFrame(generate())
    if set(resp.id)!=set(key.id) or not resp.choice.isin(["A","B"]).all():
        raise ValueError("Supply one complete batch, all ids, choices A/B. Audit missing or invalid rows.")
    df=key.merge(resp[["id","choice"]],on="id",validate="one_to_one")
    for frame,g in df.groupby("frame"):
        ctrl=g[g.kind=="control"]
        print(frame,score(g),"dominance",int((ctrl.choice==ctrl.higher_peer).sum()),len(ctrl))
        trade=g[g.kind=="trade"]
        print(trade.assign(accept=trade.choice==trade.higher_peer).groupby("ratio").accept.mean())


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--answers")
    args=ap.parse_args()
    if args.answers:
        read_choices(args.answers)
    else:
        export()
