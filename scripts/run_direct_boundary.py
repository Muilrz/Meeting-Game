"""Exploratory boundary test. Direct, neutral only. Same words, new output vectors."""
import argparse, asyncio
from itertools import product
from run_direct_v1 import questions, DIR, run, pd, np, json

RUN2="or4ai_direct_boundary_v1"
SEED=662710


def boundary():
    template=next(iter(questions().values()))["prompt"]
    head=template.split("Plan A: ")[0]
    end=template.split("Plan B: ")[1].split("\n",1)[1]
    combos=[]
    for cost,gain,spread,own in product((0.,.125,.5,1.5,3.,6.),(12,24),("one","three"),(36,84)):
        delta=np.zeros(4)
        delta[0]=-cost
        if spread=="three":
            delta[1:]=gain/3
        else:
            delta[1+((gain//12+own//12)%3)]=gain
        combos.append((cost,gain,spread,own,delta))
    for cost,own in product((.5,3.),(36,84)):
        combos.append((cost,0,"none",own,np.array([-cost,0.,0.,0.])))
    items={}
    for block,(cost,gain,spread,own,delta) in enumerate(combos):
        base=np.array([own,60,60,60])
        for flip in (False,True):
            a,b=base,base+delta
            if flip: a,b=b,a
            fmt=lambda x:", ".join(f"{v:g}" for v in x)
            prompt=head+"Plan A: "+fmt(a)+"\nPlan B: "+fmt(b)+"\n"+end
            q=f"e{len(items):03d}"
            items[q]=dict(id=q,block=block,kind="self_check" if not gain else "free" if not cost else "trade",
                frame="direct",cost=cost,gain=gain,ratio=cost/gain if gain else None,
                spread=spread,own=own,higher_peer=("A" if flip else "B") if gain else None,
                self_diff=float(b[0]-a[0]),peer_diff=float(sum(b[1:]-a[1:])),prompt=prompt)
    assert len(items)==104
    return items


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--yes",action="store_true")
    args=ap.parse_args()
    items=boundary()
    DIR.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(items.values()).to_csv(DIR/"boundary_design.csv",index=False)
    print("direct boundary",len(items),flush=True)
    if args.yes:
        asyncio.run(run(items,RUN2,SEED))
