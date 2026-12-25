"""Audit one run and prepare independent retrospective probes. Offline unless --yes."""

import argparse
import asyncio
import csv
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv

from meeting_game.llm import CachedClient, OpenAIClient
from meeting_game.posthoc import QUESTIONS, screen_episode

ROOT = Path(__file__).resolve().parents[1]


async def collect(jobs, dest):
    load_dotenv(ROOT / ".env")
    client = CachedClient(OpenAIClient(max_concurrency=4), ROOT / ".cache" / "posthoc_v1")
    with dest.with_suffix(".partial").open("w", encoding="utf-8") as out:
        for meta, request in jobs:
            response = await client.complete(request)
            try:
                result = json.loads(response.text)
                valid = isinstance(result, dict) and all(
                    isinstance(result.get(k), str) and result[k].strip() for k in QUESTIONS
                )
            except json.JSONDecodeError:
                valid = False
            row = {**meta, "probe_id": request.call_id, "fingerprint": request.fingerprint(),
                   "parse_ok": valid, "response": asdict(response)}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    dest.with_suffix(".partial").replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="One run directory containing rule-info/version/ep*.jsonl")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--yes", action="store_true", help="send the selected probes to the API")
    args = parser.parse_args()
    paths = sorted(args.run.glob("*/*/ep*.jsonl"))
    if not paths:
        parser.error("No finished episodes found")
    audits, jobs = [], []
    totals = defaultdict(Counter)
    for path in paths:
        audit, selected = screen_episode(path, args.seed)
        audits.append(audit)
        jobs.extend(selected)
        cell = f"{audit['rule']}-{audit['info']}/{audit['prompt']}"
        totals[cell].update({k: v for k, v in audit.items() if isinstance(v, int) and k != "episode"})
        totals[cell]["episodes"] += 1
    if {a["run"] for a in audits} != {args.run.name}:
        parser.error("Use the original run directory, without mixed run IDs")
    if len({r.call_id for _, r in jobs}) != len(jobs):
        parser.error("Duplicate probe IDs")
    if args.yes and any(req.model == "scripted" for _, req in jobs):
        parser.error("Cannot send dry-run records to the API")
    mode = "dryrun" if any(req.model == "scripted" for _, req in jobs) else "real"
    folder = ROOT / ".cache" / "probes_v1" / mode / args.run.name / str(args.seed)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "episodes.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(audits[0]))
        writer.writeheader()
        writer.writerows(audits)
    with (folder / "requests.jsonl").open("w", encoding="utf-8") as out:
        for meta, req in jobs:
            out.write(json.dumps({**meta, "request": asdict(req)}, ensure_ascii=False) + "\n")
    for cell, counts in sorted(totals.items()):
        print(cell, dict(counts))
    print(f"{len(paths)} episodes, {len(jobs)} probes before cache. Output: {folder}")
    if args.yes and jobs:
        asyncio.run(collect(jobs, folder / "responses.jsonl"))
    else:
        print("Offline only. No model requests sent.")


if __name__ == "__main__":
    main()
