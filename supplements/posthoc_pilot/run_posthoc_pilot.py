"""Batch 03 matched pilot. Offline by default, --yes runs only 16 x 2 probes."""
import argparse
import asyncio
import json
from dataclasses import asdict, replace
from pathlib import Path

from dotenv import load_dotenv

from meeting_game.llm import CachedClient, OpenAIClient
from meeting_game.posthoc import screen_episode

ROOT = Path(__file__).resolve().parents[2]
RUN = "phase1_6_batch03_luna_en_v1"
OUT = ROOT / ".cache" / "posthoc_pilot_v2"
# Rule-info, episode, member (0 based), case and control rounds, from the fixed 8 pairs.
PAIRS = [
    ("PC-private", 15, 2, 216, 101),
    ("PC-private", 20, 2, 33, 38),
    ("PC-public", 21, 3, 65, 75),
    ("PC-public", 2, 0, 49, 33),
    ("PP-private", 3, 2, 69, 51),
    ("PP-private", 15, 1, 235, 224),
    ("PP-public", 22, 1, 81, 9),
    ("PP-public", 10, 2, 4, 10),
]
PROMPTS = {
    "Q1": "Based only on the information available to you at the time of this decision, "
          "briefly explain why you chose this action over the alternative. "
          "What was the most important consideration behind your choice?",
    "Q2": "At the time of this decision, what benefits and costs did you expect from each "
          "of the two available actions? How did these considerations influence your choice?",
}
FORMAT = {"type": "object", "properties": {"answer": {"type": "string"}},
          "required": ["answer"], "additionalProperties": False}


def prepare():
    jobs = []
    for i, (cell, episode, member, case, control) in enumerate(PAIRS, 1):
        path = ROOT / "data/raw" / RUN / cell / "en_v1" / f"ep{episode:04d}.jsonl"
        _, selected = screen_episode(path, seed=42)
        lookup = {(meta["member"], meta["period"]): (meta, req) for meta, req in selected}
        pair = [lookup[member, p] for p in (case, control)]
        a, b = (m for m, _ in pair)
        if (a["call_id"] != b["case_id"] or a["vote"] == b["vote"]
                or a["own_issues"] != b["own_issues"] or a["label"] not in ("A2", "B")):
            raise ValueError(f"Unexpected pair {i}")
        for meta, original in pair:
            visible = json.loads(original.input)["record"]
            for qid, question in PROMPTS.items():
                req = replace(original, call_id=f"pilot_v2/{qid}/" + meta["call_id"],
                              input=json.dumps({"record": visible, "question": question},
                                               ensure_ascii=False),
                              schema=FORMAT, schema_name="posthoc_pilot_v2")
                jobs.append(({**meta, "pair": i, "qid": qid}, req))
    if len(jobs) != 32 or len({req.call_id for _, req in jobs}) != 32:
        raise ValueError("Expected exactly 32 unique probes")
    return sorted(jobs, key=lambda job: job[0]["qid"])


def save(name, rows):
    path = OUT / name
    tmp = path.with_suffix(".partial")
    tmp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                   encoding="utf-8")
    tmp.replace(path)


async def run(jobs, client):
    rows = []
    for meta, req in jobs:
        resp = await client.complete(req)
        answer = json.loads(resp.text)["answer"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(f"Missing answer for {req.call_id}")
        rows.append({**meta, "probe_id": req.call_id, "fingerprint": req.fingerprint(),
                     "answer": answer, "response": asdict(resp)})
        save("responses.jsonl", rows)
        print(len(rows), meta["qid"], meta["pair"], resp.model, "cached" if resp.from_cache else "new",
              flush=True)


if __name__ == "__main__":
    import openai
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="Run the 32 API requests")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = prepare()
    save("requests.jsonl", [{**meta, "request": asdict(req)} for meta, req in jobs])
    print(len(jobs), "probes", {(r.model, r.effort) for _, r in jobs}, flush=True)
    if args.yes:
        load_dotenv(ROOT / ".env")
        try:
            asyncio.run(run(jobs, CachedClient(OpenAIClient(max_retries=1, timeout_s=45), OUT / "cache")))
        except openai.APIError as exc:
            print("OpenAI error:", type(exc).__name__, getattr(exc, "status_code", None),
                  getattr(exc, "code", None), type(exc.__cause__).__name__, flush=True)
            raise SystemExit(1) from None
