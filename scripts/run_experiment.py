"""Run an LLM experiment from a config: comprehension quiz, then episodes.

    uv run python scripts/run_experiment.py --config configs/pilot_luna.yaml --dry-run
    uv run python scripts/run_experiment.py --config configs/pilot_luna.yaml          # estimate only
    uv run python scripts/run_experiment.py --config configs/pilot_luna.yaml --yes    # spend money

--dry-run uses a scripted agent (no network, no cost) and writes under
data/raw/dryrun/. A real run needs OPENAI_API_KEY in .env, prints the expected
number of calls and cost, and only calls the API with --yes. Finished episodes
are skipped, so an interrupted run can simply be restarted.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd
import yaml
from dotenv import load_dotenv

from meeting_game.llm import CachedClient, LLMRequest, OpenAIClient, ScriptedClient
from meeting_game.prompting import load_quiz
from meeting_game.runner import load_run, run_cells, run_quiz, specs_from_config

ROOT = Path(__file__).resolve().parents[1]
# rough per-call token assumptions for the estimate (replaced by pilot measurements)
EST_INPUT, EST_OUTPUT = 1400, 600
SHARE_ASKED = 0.85  # share of periods with tau >= 1, where agents are asked


def scripted_agent(req: LLMRequest) -> dict:
    """Dry-run stand-in: answers quiz questions correctly; in the game, asks for
    a meeting when it has an issue, with a little noise."""
    if "correct" in req.meta:
        return {"answer": req.meta["correct"]}
    own = req.meta["issues"][req.meta["member"]]
    coordinate = own > 0 if random.random() > 0.1 else own == 0
    return {
        "rationale": f"I have {own} unresolved issue(s).",
        "action": "COORDINATE" if coordinate else "PRODUCE",
    }


def estimate(cfg: dict, specs) -> tuple[int, int, float]:
    n = cfg.get("env", {}).get("n", 4)
    delta = cfg.get("env", {}).get("delta", 0.98)
    length = cfg.get("env", {}).get("length") or 1 / (1 - delta)
    game_calls = int(len(specs) * cfg["episodes"] * length * SHARE_ASKED * n)
    quiz_calls = len(specs) * len(load_quiz()) * cfg.get("quiz_repeats", 0)
    price = cfg.get("price", {"input": 0, "output": 0})
    per_call = (EST_INPUT * price["input"] + EST_OUTPUT * price["output"]) / 1e6
    return game_calls, quiz_calls, (game_calls + quiz_calls) * per_call


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="actually call the API")
    ap.add_argument("--episodes", type=int, help="override the number of episodes per cell")
    ap.add_argument("--skip-quiz", action="store_true")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.episodes is not None:
        cfg["episodes"] = args.episodes
    if args.dry_run:
        cfg["output_dir"] = str(ROOT / "data" / "raw" / "dryrun")
    else:
        cfg["output_dir"] = str(ROOT / cfg["output_dir"])
    specs = specs_from_config(cfg)

    game_calls, quiz_calls, cost = estimate(cfg, specs)
    print(f"run {cfg['run_id']}: {len(specs)} cells x {cfg['episodes']} episodes, model {cfg['model']}, effort {cfg.get('effort')}")
    print(f"expected calls: ~{game_calls:,} game + {quiz_calls:,} quiz; rough cost ~${cost:,.2f}")

    if args.dry_run:
        client = ScriptedClient(scripted_agent)
        specs = [replace(s, model="scripted") for s in specs]
    else:
        load_dotenv(ROOT / ".env")
        if not args.yes:
            print("estimate only; rerun with --yes to call the API")
            return
        client = CachedClient(OpenAIClient(max_concurrency=cfg.get("max_concurrency", 16)),
                              ROOT / ".cache" / "llm" / cfg["run_id"])

    out_root = Path(cfg["output_dir"]) / cfg["run_id"]

    async def go() -> None:
        if not args.skip_quiz and cfg.get("quiz_repeats", 0) > 0:
            frames = [await run_quiz(s, client, cfg["quiz_repeats"]) for s in specs]
            quiz = pd.concat(frames, ignore_index=True)
            out_root.mkdir(parents=True, exist_ok=True)
            quiz.to_csv(out_root / "quiz.csv", index=False)
            acc = quiz.groupby(["cell", "question"]).is_correct.mean().unstack(0)
            print("\nquiz accuracy by question and cell:\n", acc.round(2).to_string())
        done = 0
        total = len(specs) * cfg["episodes"]

        def progress(spec, e):
            nonlocal done
            done += 1
            print(f"\r episodes {done}/{total}", end="", flush=True)

        await run_cells(specs, range(cfg["episodes"]), client, cfg.get("episode_concurrency", 16), progress)
        print()

    asyncio.run(go())

    episodes, calls = load_run(out_root)
    print(f"\nfinished episodes: {len(episodes)}; agent calls logged: {len(calls)}")
    if len(calls):
        tok = calls[["input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens"]].sum()
        print("tokens:", tok.to_dict())
        print("action valid share:", round(calls.action_valid.mean(), 4),
              "| parse ok share:", round(calls.parse_ok.mean(), 4))


if __name__ == "__main__":
    sys.exit(main())
