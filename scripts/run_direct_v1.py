"""Run only the pre-existing direct allocation prompts, no other experimental arms."""
from pathlib import Path
from preference_choices import OUT, generate, np, pd, json
import argparse, asyncio, hashlib, re, time, yaml
from datetime import datetime, timezone
from dotenv import load_dotenv
from meeting_game.llm import LLMRequest, LLMResponse, CachedClient
from meeting_game.usage import MeteredClient

ROOT=Path(__file__).resolve().parents[1]
DIR=OUT/"direct_v1"
RUN="or4ai_direct_v1"
RAW=ROOT/"data/raw"/RUN
LEDGER=ROOT/".cache"/"usage"/(RUN+".jsonl")
CFG=yaml.safe_load((ROOT/"configs/or4ai_formal_private.yaml").read_text(encoding="utf8"))
BATCHES=(1,2,3)


def questions():
    items={r["id"]:r for r in generate() if r["frame"]=="direct"}
    frozen={r["id"]:r["prompt"] for r in map(json.loads,(OUT/"choices.jsonl").read_text(encoding="utf8").splitlines())}
    key=pd.read_csv(OUT/"choice_key.csv").set_index("id")
    assert len(items)==136 and set(key.query("frame=='direct'").index)==set(items)
    for q,rec in items.items():
        assert rec["prompt"]==frozen[q]
        for name in ["kind","block","higher_peer","self_diff","peer_diff","gain","own","spread","ratio"]:
            assert key.loc[q,name]==rec[name] or (rec[name] is None and pd.isna(key.loc[q,name]))
    return items


def order(b,items=None,seed=661900):
    ids=sorted(questions() if items is None else items)
    np.random.default_rng(seed+b).shuffle(ids)
    return ids


class Plain:
    def __init__(self):
        from openai import AsyncOpenAI
        self.client=AsyncOpenAI(max_retries=3,timeout=100)
    async def complete(self,req):
        start=time.monotonic()
        r=await self.client.responses.create(model=req.model,input=req.input,
              reasoning={"effort":req.effort},store=False)
        u=r.usage
        return LLMResponse(text=r.output_text,model=r.model,response_id=r.id,input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,cached_tokens=getattr(u.input_tokens_details,"cached_tokens",0) or 0,
            reasoning_tokens=getattr(u.output_tokens_details,"reasoning_tokens",0) or 0,
            latency_s=time.monotonic()-start)


def extract(text):
    s=text.strip().upper()
    return s if s in ("A","B") else None


async def run(items=None,run_id=RUN,seed=661900):
    if items is None:
        items=questions()
    raw=ROOT/"data/raw"/run_id
    ledger=ROOT/".cache"/"usage"/(run_id+".jsonl")
    load_dotenv(ROOT/".env")
    raw.mkdir(exist_ok=True,parents=True)
    client=Plain()
    meter=MeteredClient(client,ledger,CFG["price"],.50,16)
    api=CachedClient(meter,ROOT/".cache"/"llm"/run_id)
    async def one(b,j,q):
        req=LLMRequest(call_id=f"{run_id}/{b}/{q}",model=CFG["model"],effort=CFG["effort"],
                       instructions="",input=items[q]["prompt"],schema={})
        r=await api.complete(req)
        if not r.response_id or r.model!=req.model:
            raise ValueError("Unexpected response model or missing response identifier")
        return dict(batch=b,order=j,id=q,call_id=req.call_id,model=r.model,effort=req.effort,
            prompt=req.input,answer=r.text,choice=extract(r.text),time_utc=datetime.now(timezone.utc).isoformat(),
            response_digest=hashlib.sha256(r.response_id.encode()).hexdigest(),input_tokens=r.input_tokens,
            cached_tokens=r.cached_tokens,output_tokens=r.output_tokens,reasoning_tokens=r.reasoning_tokens)
    try:
        for b in BATCHES:
            file=raw/f"batch{b}.jsonl"
            rows=[json.loads(l) for l in file.read_text(encoding="utf8").splitlines()] if file.exists() else []
            done={r["id"] for r in rows}
            ids=order(b,items,seed)
            assert len(rows)==len(done) and all(r["prompt"]==items[r["id"]]["prompt"] for r in rows)
            with file.open("a",encoding="utf8") as h:
                for start in range(0,len(ids),16):
                    tasks=[one(b,j,q) for j,q in enumerate(ids) if start<=j<start+16 and q not in done]
                    out=await asyncio.gather(*tasks,return_exceptions=True)
                    for r in out:
                        if not isinstance(r,Exception):
                            h.write(json.dumps(r)+"\n")
                            done.add(r["id"])
                    h.flush()
                    if tasks:
                        print("batch",b,"saved",len(done),"cost",round(meter.spent,5),flush=True)
                    errs=[r for r in out if isinstance(r,Exception)]
                    if errs:
                        raise RuntimeError((len(errs),type(errs[0]).__name__,getattr(errs[0],"status_code",None)))
            assert len(done)==len(items)
    finally:
        await client.client.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--yes",action="store_true")
    args=ap.parse_args()
    print(CFG["model"], CFG["effort"],len(questions()),"per batch",len(BATCHES),"batches",flush=True)
    if args.yes:
        asyncio.run(run())
