"""Same role, reorder outcomes: member 1 is now shown last."""
import argparse, asyncio
from run_direct_v1 import questions, DIR, run, pd

RUN3="or4ai_direct_position_v1"
SEED3=661420


def reordered():
    items=questions()
    for r in items.values():
        lines=r["prompt"].splitlines()
        assert "order you, member 2, member 3, member 4." in lines[0]
        lines[0]=lines[0].replace("order you, member 2, member 3, member 4.",
                                  "order member 2, member 3, member 4, you.")
        for j in (1,2):
            label,text=lines[j].split(": ")
            vals=text.split(", ")
            lines[j]=label+": "+", ".join(vals[1:]+vals[:1])
        r["prompt"]="\n".join(lines)
    return items


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--yes",action="store_true")
    args=ap.parse_args()
    items=reordered()
    pd.DataFrame(items.values()).to_csv(DIR/"position_design.csv",index=False)
    print("direct position",len(items),flush=True)
    if args.yes:
        asyncio.run(run(items,RUN3,SEED3))
